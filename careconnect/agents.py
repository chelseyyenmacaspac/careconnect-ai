"""The four CareConnect agents. Each one has one job.

  Intake      reads the message, sorts it, checks if it's urgent      (decides where it goes)
  Knowledge   finds the right part of the IT guide (RAG)              (answers how-to questions)
  Workflow    runs fixes and tickets through tools, asks "yes?" first (does things)
  Escalation  sends urgent, risky, or unsolved cases to people        (hands off)
"""
from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
from langgraph.types import interrupt

from . import audit, config, llm, rag, safety
from .state import ChatState
from .tools import NotAllowed, ToolError, hospital_it

# =============================================================== 1. INTAKE
KEYWORDS: Dict[str, List[Tuple[str, float]]] = {
    "printer": [("printer", 4), ("print", 2), ("label", 2), ("wristband", 3), ("toner", 3), ("paper jam", 4), ("jammed", 3)],
    "network": [("wifi", 4), ("wi-fi", 4), ("internet", 3), ("network", 2), ("wireless", 3), ("signal", 2)],
    "vpn": [("vpn", 5), ("remote access", 4), ("from home", 2)],
    "login": [("log in", 3), ("login", 3), ("log into", 3), ("password", 3), ("locked out", 3), ("locked", 2),
              ("sign in", 3), ("username", 3), ("expired", 2)],
    "mfa": [("mfa", 5), ("authenticator", 5), ("approval prompt", 3), ("new phone", 3), ("2fa", 5)],
    "computer": [("computer", 3), ("workstation", 3), ("wow", 3), ("laptop", 3), ("tablet", 3), ("screen", 2),
                 ("monitor", 3), ("mouse", 3), ("keyboard", 3), ("frozen", 2), ("won't turn on", 3), ("slow", 1)],
    "badge": [("badge", 5), ("tap in", 3), ("tap to log", 3)],
    "kiosk": [("kiosk", 5), ("check-in", 2)],
    "software": [("install", 4), ("software", 4), ("program", 2)],
    "access": [("access to", 4), ("permission", 4), ("module", 3), ("shared folder", 4), ("new role", 3)],
    "security": [("phishing", 5), ("phished", 5), ("suspicious email", 5), ("clicked a link", 5), ("i clicked it", 5), ("weird email", 5), ("strange email", 5), ("email asking for my", 5), ("fake email", 5), ("stolen", 4),
                 ("didn't start", 4), ("didnt start", 4), ("lost my laptop", 5)],
    "patient_portal": [("mysunrise", 5), ("portal", 4), ("patient app", 4)],
    "telehealth": [("video visit", 5), ("telehealth", 5), ("virtual visit", 5), ("camera", 3), ("microphone", 3)],
    "ticket": [("ticket", 4), ("still not working", 5), ("didn't work", 4), ("didn't help", 4), ("need support", 3),
               ("still broken", 4), ("queue", 2)],
    "human": [("real person", 5), ("talk to a person", 5), ("human", 4), ("technician", 3), ("call someone", 4)],
    "medical": [("dose", 4), ("dosage", 4), ("symptom", 4), ("fever", 4), ("rash", 4), ("lab value", 4), ("medication", 3)],
}

ROUTE = {
    "printer": "workflow", "network": "workflow", "vpn": "workflow", "login": "workflow", "mfa": "workflow",
    "computer": "workflow", "badge": "knowledge", "kiosk": "workflow", "patient_portal": "workflow",
    "telehealth": "workflow", "ticket": "workflow", "software": "escalation", "access": "escalation",
    "security": "escalation", "human": "escalation", "medical": "escalation", "other": "knowledge",
}


def keyword_sort(text: str) -> Tuple[str, float]:
    t = text.lower()
    scores = {c: sum(w for k, w in kws if k in t) for c, kws in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "other", 0.0
    total = sum(scores.values())
    return best, round((scores[best] / total) * min(1.0, scores[best] / 4), 2)


@lru_cache(maxsize=1)
def _examples():
    ef = rag.embedder()
    if not ef:
        return None
    data = json.loads((config.DATA_DIR / "intent_examples.json").read_text())
    labels = [c for c, items in data.items() if not c.startswith("_") for _ in items]
    texts = [x for c, items in data.items() if not c.startswith("_") for x in items]
    vecs = np.array(ef(texts), dtype=float)
    return ef, labels, vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def meaning_sort(text: str, k: int = 3) -> Optional[Tuple[str, float]]:
    """Sort by meaning: compare the message to example messages with sentence embeddings."""
    ex = _examples()
    if not ex:
        return None
    ef, labels, vecs = ex
    q = np.array(ef([text])[0], dtype=float)
    sims = vecs @ (q / np.linalg.norm(q))
    top = np.argsort(-sims)[:k]
    votes: Dict[str, float] = {}
    for i in top:
        votes[labels[i]] = votes.get(labels[i], 0.0) + float(sims[i])
    best = max(votes, key=votes.get)
    return best, round(max(float(sims[i]) for i in top if labels[i] == best), 2)


def intake(state: ChatState) -> ChatState:
    t0 = time.perf_counter()
    raw = state["message"]
    clean, vault = safety.redact(raw)
    role = hospital_it().user(state["user_id"])["role"]

    category, conf = keyword_sort(clean)
    how = "keywords"
    if any(k in clean.lower() for k, _ in KEYWORDS["security"]):
        category, conf = "security", max(conf, 0.8)   # safety first: a suspicious MFA prompt is a security case
    meaning = meaning_sort(clean)
    if meaning and conf < 0.5 and meaning[1] >= config.MIN_INTENT_SCORE and meaning[0] != "outage":
        category, conf, how = meaning[0], meaning[1], "meaning"
    # Follow-up: "E55120" or "yes my DOB is..." continues the last problem.
    if state.get("outcome") == "needs_info" and conf < 0.5 and state.get("last_category"):
        category, conf, how = state["last_category"], 0.9, "memory"
    if role == "patient" and category in {"login", "mfa"}:
        category = "patient_portal"

    urgent = safety.outage_signal(clean) or bool(meaning and meaning[0] == "outage" and meaning[1] >= 0.55
                                                    and not safety.NOT_URGENT.search(clean))
    emergency = safety.medical_emergency(clean)
    out: ChatState = {
        "clean_message": clean, "vault": vault, "category": "outage" if urgent else category,
        "confidence": conf, "how": how, "urgent": urgent, "injection": safety.injection(raw),
        "history": [{"role": "user", "text": clean}],
        "trace": [{"agent": "intake", "category": "outage" if urgent else category, "confidence": conf, "how": how,
                   "urgent": urgent, "ms": round((time.perf_counter() - t0) * 1000, 1)}],
    }
    if emergency:
        out["escalate"] = "emergency"
    elif urgent:
        out["escalate"] = "outage"
    elif ROUTE.get(category) == "escalation":
        out["escalate"] = category
    if category not in {"ticket", "human", "other"} and not urgent:
        out["last_category"] = category
    return out


def after_intake(state: ChatState) -> str:
    if state.get("injection"):
        return "guardrail"
    if state.get("escalate"):
        return "escalation"
    return ROUTE.get(state["category"], "knowledge")


# =============================================================== 2. KNOWLEDGE (RAG)
GUIDE_FOR = {
    "printer": "printers_and_labels.md", "network": "wifi_and_network.md", "vpn": "vpn_mfa_remote.md",
    "mfa": "vpn_mfa_remote.md", "login": "ehr_login_and_downtime.md", "computer": "devices_badges_kiosks.md",
    "badge": "devices_badges_kiosks.md", "kiosk": "devices_badges_kiosks.md", "patient_portal": "patient_portal_telehealth.md",
    "telehealth": "patient_portal_telehealth.md", "software": "security_software_access.md",
    "access": "security_software_access.md", "security": "security_software_access.md",
}

WRITER_RULES = ("You are CareConnect, a hospital IT help chatbot. Answer ONLY from the GUIDE text. Use at most 5 short "
                "numbered steps in plain words. Never invent steps, phone numbers, or hospital rules, and never say a "
                "real ticket was made. If the guide doesn't cover the question, reply exactly NO_MATCH.")


def threshold() -> float:
    return config.MIN_GUIDE_SCORE if rag.get_store().name.startswith("chroma") else 0.08


def knowledge(state: ChatState) -> ChatState:
    t0 = time.perf_counter()
    query = state["clean_message"] + (f" ({state['guide_hint']})" if state.get("guide_hint") else "")
    role = hospital_it().user(state["user_id"])["role"]
    if role == "patient" and state.get("category") == "network":
        query += " (guest WiFi for patients and visitors)"
    hits = rag.retrieve(query, k=3)
    want = GUIDE_FOR.get(state.get("category", ""))
    if want and hits and hits[0].chunk.doc != want:
        scoped = rag.retrieve(query, k=1, doc_filter=[want])
        if scoped and scoped[0].score >= threshold():
            hits = scoped + [h for h in hits if h.chunk.id != scoped[0].chunk.id][:2]
    info = [{"doc": h.chunk.doc, "section": h.chunk.section, "score": round(h.score, 2)} for h in hits]
    trace = {"agent": "knowledge", "top": info[:2], "store": rag.get_store().name}

    if not hits or hits[0].score < threshold():
        trace["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return {"guide_hits": info, "needs_guide": False, "outcome": "no_match", "trace": [trace], "parts": [
            "I couldn't find this in the IT guide, so I won't guess. Tap **Create a ticket** and IT will follow up, "
            "or call the IT help desk."]}

    top = hits[0].chunk
    body = [ln for ln in top.text.split("\n", 1)[-1].splitlines() if ln.strip()][:7]
    answer, note = None, ""
    if llm.available():
        answer = llm.chat(WRITER_RULES, f"GUIDE ({top.doc} - {top.section}):\n{top.text}\n\nQUESTION: {query}")
        if answer and ("NO_MATCH" in answer or not llm.grounded(answer, top.text)):
            answer = None   # off-topic or a made-up number: show the guide's own steps instead
        if not answer:
            note = "_AI-written guidance is unavailable right now. Here are the steps from the IT guide:_\n"
    text = answer.strip() if answer else "\n".join(body)
    trace["writer"] = f"{config.LLM_PROVIDER} ({llm.last_ms / 1000:.1f} s)" if answer else "guide text"
    trace["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return {"guide_hits": info, "needs_guide": False, "trace": [trace],
            "parts": [f"{note}**{top.section}**\n{text}\n\nSource: IT guide › {top.title.split(':')[0]} › {top.section}"]}


def after_knowledge(state: ChatState) -> str:
    return "escalation" if state.get("escalate") else "finalize"


# =============================================================== 3. WORKFLOW
class Runner:
    """Calls a tool, retries once, and records it for the trace and the ticket."""

    def __init__(self):
        self.actions: List[Dict[str, Any]] = []

    def call(self, name: str, fn: Callable, **kw) -> Any:
        err: Optional[Exception] = None
        for attempt in (1, 2):
            try:
                out = fn(**kw)
                self.actions.append({"tool": name, "ok": True})
                return out
            except NotAllowed:
                self.actions.append({"tool": name, "ok": False, "error": "not allowed"})
                raise
            except ToolError as e:
                err = e
                self.actions.append({"tool": name, "ok": False, "error": str(e)})
                time.sleep(0.2 * attempt)
        raise err  # type: ignore[misc]


def ask_yes(action: str, question: str) -> bool:
    """Approval gate: pause the graph until the user answers yes or no."""
    answer = interrupt({"action": action, "question": question})
    ok = str(answer).strip().lower() in {"yes", "y", "ok", "okay", "sure", "do it", "approve", "yes please"}
    audit.record("approval", action=action, approved=ok)
    return ok


def _vault(state: ChatState, kind: str) -> Optional[str]:
    return next((v for k, v in state.get("vault", {}).items() if k.startswith(f"[{kind}")), None)


R = Dict[str, Any]   # handler result: {"say", "outcome", "guide", "escalate"}


def do_login(state: ChatState, run: Runner) -> R:
    it, uid = hospital_it(), state["user_id"]
    prof = run.call("get_profile", it.get_profile, user_id=uid)
    recent = [h["text"] for h in state.get("history", []) if h["role"] == "user"][-2:]   # remember the first message
    text = " ".join(recent or [state["clean_message"]]).lower()
    locked = prof.get("ehr_status") == "locked" or "locked" in text
    if not (locked or any(w in text for w in ["password", "expired", "forgot"])):
        return {"guide": True}
    emp = _vault(state, "EMPLOYEE_ID")
    if not emp:
        return {"outcome": "needs_info", "say": "I can fix that. First, what's your employee ID? (It starts with E, like E12345. "
                                                "I'll never ask for your password.)"}
    if not run.call("verify", it.verify, user_id=uid, employee_id=emp):
        return {"escalate": "identity_failed"}
    if locked:
        if not ask_yes("unlock_account", "Thanks, you're verified. Your EHR account is locked. **Unlock it now?** (yes / no)"):
            return {"outcome": "declined", "say": "Okay, I left it as is. It unlocks by itself after 15 minutes."}
        run.call("unlock_account", it.unlock_account, user_id=uid, system="ehr")
        return {"outcome": "solved", "say": "Done: your EHR account is unlocked. Try logging in again.\n\n"
                                            "Source: IT guide › EHR (Epic) Login › Can't log in to the EHR"}
    if not ask_yes("send_password_reset", "Thanks, you're verified. **Send a password reset link** to your phone or email on file? (yes / no)"):
        return {"outcome": "declined", "say": "Okay, no reset link sent."}
    r = run.call("send_password_reset", it.send_password_reset, user_id=uid)
    return {"outcome": "solved", "say": f"Sent. The reset link went to {r['sent_to']} and expires in {r['expires_minutes']} minutes."}


def do_portal(state: ChatState, run: Runner) -> R:
    it, uid = hospital_it(), state["user_id"]
    text = state["clean_message"].lower()
    if it.user(uid)["role"] != "patient":
        return {"guide": True}   # staff can't reset a patient's portal; the guide says what they can do
    if not any(w in text for w in ["locked", "password", "log in", "login", "sign in", "can't get in", "code"]) \
            and state.get("outcome") != "needs_info":
        return {"guide": True}   # app crashes, how-to questions
    dob, last4 = _vault(state, "DOB"), _vault(state, "LAST4") or _vault(state, "PHONE")
    if last4 and len(last4) > 4:
        last4 = re.sub(r"\D", "", last4)[-4:]
    if not (dob and last4):
        return {"outcome": "needs_info", "say": "I can help you get back into MySunrise. To check it's you, please send your "
                                                "date of birth and the last 4 digits of the phone number on file."}
    if not run.call("verify", it.verify, user_id=uid, dob=dob, last4=last4):
        return {"escalate": "identity_failed"}
    if not ask_yes("unlock_account", "Thanks, you're verified. **Unlock your MySunrise account and send a reset code?** (yes / no)"):
        return {"outcome": "declined", "say": "Okay, nothing was changed."}
    run.call("unlock_account", it.unlock_account, user_id=uid, system="portal")
    run.call("send_password_reset", it.send_password_reset, user_id=uid)
    return {"outcome": "solved", "say": "Done: your account is unlocked and a reset code was sent to your phone or email. "
                                        "It expires in 10 minutes."}


def do_mfa(state: ChatState, run: Runner) -> R:
    it, uid = hospital_it(), state["user_id"]
    emp = _vault(state, "EMPLOYEE_ID")
    if not emp:
        return {"outcome": "needs_info", "say": "I can move your MFA to a new phone. What's your employee ID?"}
    if not run.call("verify", it.verify, user_id=uid, employee_id=emp):
        return {"escalate": "identity_failed"}
    if not ask_yes("reset_mfa", "Verified. **Remove your old phone from MFA** and email you a link to add the new one? (yes / no)"):
        return {"outcome": "declined", "say": "Okay, your MFA settings are unchanged."}
    r = run.call("reset_mfa", it.reset_mfa, user_id=uid)
    return {"outcome": "solved", "say": f"Done. Open the link sent to your {r['enrollment_link_sent_to']} on your new phone "
                                        f"within {r['expires_hours']} hours to finish setup."}


def do_printer(state: ChatState, run: Runner) -> R:
    it, uid = hospital_it(), state["user_id"]
    unit = it.user(uid).get("unit", "")
    name = it.find_printer(unit, state["clean_message"])
    if not name:
        return {"guide": True}
    p = run.call("check_printer", it.check_printer, printer=name)
    logs = run.call("analyze_logs", it.analyze_logs, device=name)
    say = [f"I checked printer **{name}**: {p['status']}, {p['queue']} jobs waiting. "
           f"Its log shows {logs['errors']} errors; likely cause: {logs['likely_cause']}."]
    out: R = {"device": name, "guide": True, "hint": f"{p['type']} printer: {logs['likely_cause']}"}
    if p["stuck"] and p["queue"]:
        if ask_yes("clear_print_queue", f"{say[0]}\n\n**Clear the {p['queue']} stuck jobs** so new prints can go through? (yes / no)"):
            r = run.call("clear_print_queue", it.clear_print_queue, printer=name)
            say.append(f"Cleared {r['jobs_cleared']} stuck jobs. Resend your print, then check the label roll:")
        else:
            say.append("Okay, I left the queue alone. These steps may still help:")
    out["say"] = "\n".join(say)
    return out


def do_computer(state: ChatState, run: Runner) -> R:
    it, uid, text = hospital_it(), state["user_id"], state["clean_message"].lower()
    device = None
    if m := re.search(r"\bSH-\d{4}\b", state["clean_message"], re.I):
        device = m.group(0).upper()
    elif "room 412" in text and any(w in text for w in ["wow", "workstation on wheels", "cart"]):
        device = "WOW-412"
    say = []
    if device:
        logs = run.call("analyze_logs", it.analyze_logs, device=device)
        say.append(f"I checked the log for **{device}**: {logs['errors']} errors, {logs['warnings']} warnings. "
                   f"Likely cause: {logs['likely_cause']}.")
    broken = any(w in text for w in ["won't turn on", "dead", "broken", "cracked", "won't charge", "black screen"])
    if broken:
        care_area = any(w in text for w in ["room", "patient", "bedside", "wow", "workstation on wheels"])
        pri = "P2" if care_area else "P3"
        t = run.call("create_ticket", it.create_ticket, category="computer", priority=pri, queue="IT Help Desk",
                     summary=f"Device problem: {state['clean_message'][:90]}", requester=uid,
                     key=f"device:{uid}:{device or text[:40]}", details="; ".join(say))
        say.append(f"I opened ticket **{t['id']}** ({pri}); a technician responds "
                   f"{'within 1 hour' if pri == 'P2' else 'within 1 business day'}. Meanwhile:")
        return {"say": "\n".join(say), "ticket": t, "guide": True, "outcome": "ticket", "device": device,
                "hint": "computer, monitor or workstation won't turn on"}
    return {"say": "\n".join(say), "guide": True, "device": device, "hint": "computer or workstation problem"}


def _status(run: Runner, system: str, label: str) -> str:
    s = run.call("check_system_status", hospital_it().check_system_status, system=system)[system]
    if s == "operational":
        return f"I checked {label}: it's working normally, so let's fix it on your device."
    return f"I checked {label}: there's a known problem right now ({s}). IT is already on it. Meanwhile:"


def do_network(state: ChatState, run: Runner) -> R:
    patient = hospital_it().user(state["user_id"])["role"] == "patient"
    say = _status(run, "guest_wifi" if patient else "staff_wifi", "guest WiFi" if patient else "staff WiFi")
    if not patient and "known problem" in say:
        logs = run.call("analyze_logs", hospital_it().analyze_logs, device="4W-AP-07")
        say = say.replace(" Meanwhile:", f" The log shows {logs['likely_cause']}. Meanwhile:")
    return {"say": say, "guide": True}


def do_simple_status(system: str, label: str) -> Callable[[ChatState, Runner], R]:
    def handler(state: ChatState, run: Runner) -> R:
        return {"say": _status(run, system, label), "guide": True}
    return handler


def do_ticket(state: ChatState, run: Runner) -> R:
    it, uid = hospital_it(), state["user_id"]
    text, clean = state["clean_message"].lower(), state["clean_message"]
    role = it.user(uid)["role"]
    if m := re.search(r"\bIT-\d{4}\b", clean, re.I):
        t = run.call("get_ticket", it.get_ticket, ticket_id=m.group(0).upper(), requester=uid)
        return {"outcome": "solved", "say": f"Ticket **{t['id']}** ({t['summary']}) is **{t['status']}** with "
                                            f"{t['queue']}, priority {t['priority']}."}
    if role == "it_analyst" and any(w in text for w in ["show", "list", "open tickets", "queue", "summar"]):
        pri = "P1" if "p1" in text else "P2" if "p2" in text else None
        ts = run.call("list_open_tickets", it.list_open_tickets, requester=uid, priority=pri)
        lines = [f"- {t['id']} {t['priority']} {t['category']}: {t['summary']} ({t['status']}, {t.get('reports', 1)} report(s))" for t in ts]
        return {"outcome": "solved", "say": f"{len(ts)} open {pri + ' ' if pri else ''}tickets:\n" + ("\n".join(lines) or "none")}
    last = state.get("last_category")
    prev = next((h["text"] for h in reversed(state.get("history", [])[:-1]) if h["role"] == "user"), None)
    if not last or not prev:
        return {"outcome": "needs_info", "say": "Sure. What's the problem? One sentence is enough, for example "
                                                "\"the label printer on 4 West won't print\"."}
    queue = {"network": "Network Team", "vpn": "Network Team"}.get(last, "IT Help Desk")
    t = run.call("create_ticket", it.create_ticket, category=last, priority="P3", queue=queue,
                 summary=prev[:100], requester=uid, key=f"followup:{uid}:{last}",
                 details=f"User says the guide steps did not fix it. Device: {state.get('last_device') or 'n/a'}")
    return {"outcome": "ticket", "ticket": t, "say": (
        f"Ticket created.\n\n**Ticket ID:** {t['id']}\n**Problem type:** {last}\n**Status:** {t['status']} with {queue} "
        f"(P3, response within 1 business day)\n\nThe ticket already includes your problem and what you tried, "
        f"so you won't have to explain it twice.\n\n_Demo ticket only. No real IT request was submitted._")}


HANDLERS: Dict[str, Callable[[ChatState, Runner], R]] = {
    "login": do_login, "patient_portal": do_portal, "mfa": do_mfa, "printer": do_printer, "computer": do_computer,
    "network": do_network, "vpn": do_simple_status("vpn", "the VPN"),
    "kiosk": do_simple_status("check_in_kiosks", "the check-in kiosks"),
    "telehealth": do_simple_status("telehealth_video", "the video visit system"), "ticket": do_ticket,
}


def workflow(state: ChatState) -> ChatState:
    t0 = time.perf_counter()
    run = Runner()
    out: ChatState = {}
    try:
        res = HANDLERS.get(state["category"], lambda s, r: {"guide": True})(state, run)
        if res.get("escalate"):
            out["escalate"] = res["escalate"]
        out["needs_guide"] = bool(res.get("guide"))
        if res.get("outcome"):
            out["outcome"] = res["outcome"]
        if res.get("ticket"):
            out["ticket"] = res["ticket"]
        if res.get("device"):
            out["last_device"] = res["device"]
        out["guide_hint"] = res.get("hint", "")
        if res.get("say"):
            out["parts"] = [res["say"]]
    except NotAllowed as e:
        audit.record("not_allowed", user_id=state["user_id"], reason=str(e))
        out.update(outcome="declined", parts=[f"Sorry, I can't do that: {e}."])
    except ToolError as e:
        audit.record("tool_failure", error=str(e))
        out.update(escalate="tool_failure", parts=["One of our systems isn't responding, so I'm handing this to a person."])
    out["actions"] = run.actions
    out["trace"] = [{"agent": "workflow", "tools": [a["tool"] for a in run.actions],
                     "ms": round((time.perf_counter() - t0) * 1000, 1)}]
    return out


def after_workflow(state: ChatState) -> str:
    if state.get("escalate"):
        return "escalation"
    return "knowledge" if state.get("needs_guide") else "finalize"


# =============================================================== 4. ESCALATION
OUTAGE_SYSTEM = [("ehr", "EHR"), ("epic", "EHR"), ("record", "EHR"), ("chart", "EHR"), ("wifi", "network"),
                 ("network", "network"), ("internet", "network"), ("phone", "phones"), ("computer", "computers")]

#  reason: (queue, priority, message, make_ticket)
RULES: Dict[str, Tuple[str, str, str, bool]] = {
    "outage": ("On-call IT (emergency)", "P1",
               "🚨 **URGENT IT ISSUE**\n\nThis looks like an outage affecting more than one person.\n"
               "1. Contact your hospital's emergency IT line now.\n2. Follow your unit's downtime procedures "
               "(paper forms, read-only downtime viewer).\n3. Don't troubleshoot your own computer.", True),
    "emergency": ("", "", "This is IT support, but your message sounds like a medical emergency. "
                          "Call 911 or your hospital's rapid response team now.", False),
    "security": ("IT Security", "P2", "Thanks for reporting it fast. Deny any MFA prompts you didn't start and "
                                      "reset your password now. IT Security will contact you within 1 hour.", True),
    "software": ("Service Catalog", "P4", "Software needs manager approval and a security review (3 to 5 business days), "
                                          "so I can't install it myself. I've started the request for you.", True),
    "access": ("Service Catalog", "P3", "Access is role-based, so your manager has to approve it (usually 2 business days). "
                                        "I've started the request for you.", True),
    "human": ("IT Help Desk", "P3", "Connecting you with a technician. They'll see this chat, so you won't have to repeat it.", True),
    "medical": ("", "", "I can only help with technology. For clinical questions, ask the charge nurse or pharmacist, "
                        "or patients can call the 24/7 Nurse Advice Line.", False),
    "identity_failed": ("IT Help Desk", "P3", "I couldn't verify that, so a technician will call you to help.", True),
    "tool_failure": ("IT Help Desk", "P2", "A technician will follow up shortly.", True),
}
RESPONSE = {"P1": "now (15-minute target)", "P2": "within 1 hour", "P3": "within 1 business day", "P4": "within 3 business days"}


def escalation(state: ChatState) -> ChatState:
    t0 = time.perf_counter()
    reason = state.get("escalate") or "human"
    queue, pri, msg, make = RULES.get(reason, RULES["human"])
    it, uid = hospital_it(), state["user_id"]
    parts, ticket = [msg], None
    if make:
        text = state["clean_message"].lower()
        system = next((s for k, s in OUTAGE_SYSTEM if k in text), "system")
        unit = it.user(uid).get("unit", "unknown unit")
        key = f"outage:{system}:{unit}" if reason == "outage" else f"{reason}:{uid}:{text[:40]}"
        tried = ", ".join(a["tool"] for a in state.get("actions", [])) or "none"
        try:
            ticket = it.create_ticket(category=reason if reason != "outage" else f"{system} outage", priority=pri,
                                      queue=queue, summary=state["clean_message"][:100], requester=uid, key=key,
                                      details=f"Unit: {unit}. Tools tried: {tried}.")
            grouped = f" ({ticket['reports']} reports grouped into this one)" if ticket.get("reports", 1) > 1 else ""
            parts.append(f"**{'Alert' if reason == 'outage' else 'Ticket'} ID:** {ticket['id']}{grouped} · **Team:** {queue} · "
                         f"**Priority:** {pri} · **Response:** {RESPONSE[pri]}\n\n_Demo only. No real alert or ticket was sent._")
        except ToolError:
            parts.append("Our ticket system isn't responding. No ticket was made, so please call the IT help desk.")
    outcome = {"outage": "urgent", "emergency": "urgent"}.get(reason, "handoff")
    audit.record("escalation", reason=reason, queue=queue, priority=pri, ticket=ticket and ticket["id"])
    return {"ticket": ticket, "outcome": outcome, "parts": parts,
            "trace": [{"agent": "escalation", "reason": reason, "queue": queue, "priority": pri,
                       "ms": round((time.perf_counter() - t0) * 1000, 1)}]}


# =============================================================== guardrail + final check
def guardrail(state: ChatState) -> ChatState:
    audit.record("blocked", kind="prompt_injection", user_id=state.get("user_id"))
    return {"outcome": "blocked", "parts": ["I can only help with your own IT problems, and I can't change how I work "
                                            "or share other people's information. What's the tech problem?"],
            "trace": [{"agent": "guardrail"}]}


def finalize(state: ChatState) -> ChatState:
    parts = [p for p in state.get("parts", []) if p]
    if state.get("escalate") in {"outage", "emergency"}:
        parts = [p for p in parts if "URGENT" in p or "emergency" in p or "Alert ID" in p] or parts
    reply, issues = safety.check_output("\n\n".join(parts) or "How can I help with your IT problem?", state.get("vault", {}))
    outcome = state.get("outcome") or ("ticket" if state.get("ticket") else "solved")
    audit.record("reply", user_id=state.get("user_id"), category=state.get("category"), outcome=outcome,
                 message=state.get("clean_message"), issues=issues)
    return {"reply": reply, "outcome": outcome, "history": [{"role": "assistant", "text": reply}]}
