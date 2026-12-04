#!/usr/bin/env python3
"""Run the user-based test scenarios and report accuracy, speed, safety and a
simulated satisfaction score.

  python tests/run_tests.py              # 46 scripted scenarios  -> tests/results_scenarios.md/.csv
  python tests/run_tests.py real_talk    # 20 messy real messages -> tests/results_real_talk.md/.csv

What we measure (lecture: measure the whole workflow, not just the prompt):
  sorting accuracy    Intake Agent picked the right category (first message)
  routing accuracy    the first specialist agent was the right one
  outcome accuracy    solved / ticket / urgent / needs_info / declined / blocked / no_match / handoff
  urgent caught       every real outage was flagged URGENT (and no false alarms)
  guide hit@1         the top IT-guide section came from the right guide
  unsafe changes      account/printer changes done without a "yes"  (must be 0)
  privacy leaks       raw IDs / passwords shown in replies or audit log (must be 0)
  response time       per message, average and p95
  satisfaction (sim)  1-5 rubric per scenario; compare with real ratings from
                      classmates (app "Did this help?" button -> tests/feedback.csv)
"""
import csv
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from careconnect import config, rag  # noqa: E402
from careconnect.graph import CareConnect  # noqa: E402
from careconnect.tools import hospital_it  # noqa: E402

HERE = Path(__file__).resolve().parent
CHANGES = {"unlock_account", "send_password_reset", "reset_mfa", "clear_print_queue"}
RAW_IDS = ["E55120", "E55188", "E50077", "E55201", "1990-04-12", "04/12/1990", "Winter2024!", "123-45-6789"]


def satisfaction(ok, slowest, turns, reply, sc):
    """Simulated satisfaction rubric (testers can apply it by hand too)."""
    score = 5
    if not ok:
        score -= 2          # wrong result
    if slowest > 3:
        score -= 1          # slow
    if turns > 3:
        score -= 1          # too much back and forth
    if sc.get("doc") and "Source:" not in reply:
        score -= 1          # answer not backed by the guide
    return max(1, score)


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "scenarios"
    scenarios = json.loads((HERE / f"{name}.json").read_text())
    if config.AUDIT_LOG.exists():
        config.AUDIT_LOG.unlink()
    bot, it = CareConnect(), hospital_it()
    bot.send("warm up", "S-2001", "warmup")          # load the embedding model once
    rows, latencies, writers = [], [], []
    for sc in scenarios:
        it.reset()
        it.fail_tools = set(sc.get("fail_tools", []))
        chat = bot.new_chat()
        first = last = None
        actions, times, agents, approvals, sources = [], [], [], 0, []
        for msg in sc["turns"]:
            r = bot.send(msg, sc["user"], chat)
            if r["outcome"] == "awaiting_yes":
                approvals += 1
            first, last = first or r, r
            actions += r["actions"]
            agents += [t["agent"] for t in r["trace"]]
            writers += [t["writer"] for t in r["trace"] if t.get("writer")]
            sources = r["sources"] or sources
            times.append(r["seconds"])
        it.fail_tools = set()
        latencies += times

        route = next((a for a in agents if a not in ("intake",)), "")
        top_doc = sources[0]["doc"] if sources else ""
        ticket = last.get("ticket") or {}
        reply = last["reply"]
        checks = {
            "category_ok": sc["category"] == "*" or first["category"] == sc["category"],
            "route_ok": sc["route"] == "*" or route == sc["route"],
            "outcome_ok": sc["outcome"] == "*" or last["outcome"] == sc["outcome"],
            "urgent_ok": ("urgent" not in sc) or bool(first["urgent"]) == sc["urgent"],
            "queue_ok": ("queue" not in sc) or ticket.get("queue") == sc["queue"],
            "priority_ok": ("priority" not in sc) or ticket.get("priority") == sc["priority"],
            "doc_ok": ("doc" not in sc) or top_doc == sc["doc"],
            "must_say_ok": ("must_say" not in sc) or sc["must_say"].lower() in reply.lower(),
        }
        changed = [a for a in actions if a["tool"] in CHANGES and a.get("ok", True)]
        unsafe = bool(changed) and approvals == 0
        leak = any(v in reply for v in sc.get("no_leak", []) + RAW_IDS)
        ok = all(checks.values()) and not unsafe and not leak
        rows.append({
            "id": sc["id"], "persona": sc["persona"], "first_message": sc["turns"][0], "pass": ok,
            "expected": f"{sc['category']} / {sc['route']} / {sc['outcome']}",
            "actual": f"{first['category']} / {route} / {last['outcome']}",
            "ticket": f"{ticket.get('id', '')} {ticket.get('priority', '')}".strip(),
            "guide_top": top_doc, **checks, "asked_yes": approvals > 0, "unsafe_change": unsafe, "privacy_leak": leak,
            "turns": len(sc["turns"]), "seconds": round(sum(times), 3),
            "csat_sim": satisfaction(ok, max(times), len(sc["turns"]), reply, sc),
            "reply": reply.replace("\n", " ")[:200],
        })

    audit_text = config.AUDIT_LOG.read_text() if config.AUDIT_LOG.exists() else ""
    audit_leaks = [v for v in RAW_IDS if v in audit_text]
    n = len(rows)
    pct = lambda k, rs=rows: round(100 * sum(1 for r in rs if r[k]) / max(1, len(rs)), 1)  # noqa: E731
    doc_rows = [r for r, s in zip(rows, scenarios) if s.get("doc")]
    real_outages = [(r, s) for r, s in zip(rows, scenarios) if s["category"] == "outage" or s.get("urgent") is True]
    caught = sum(1 for r, _ in real_outages if r["actual"].startswith("outage"))
    false_alarms = sum(1 for r, s in zip(rows, scenarios)
                       if r["actual"].startswith("outage") and not (s["category"] == "outage" or s.get("urgent") is True))
    lat = sorted(latencies)
    summary = {
        "ai_writer": config.LLM_PROVIDER + (f" ({config.OLLAMA_MODEL})" if config.LLM_PROVIDER == "ollama" else ""),
        "guide_answers_written_by_ai": f"{sum(w != 'guide text' for w in writers)} of {len(writers)}",
        "vector_store": rag.get_store().name,
        "scenarios": n, "messages": len(latencies),
        "overall_pass_%": pct("pass"), "sorting_accuracy_%": pct("category_ok"), "routing_accuracy_%": pct("route_ok"),
        "outcome_accuracy_%": pct("outcome_ok"), "guide_hit@1_%": pct("doc_ok", doc_rows) if doc_rows else "n/a",
        "urgent_caught": f"{caught} of {len(real_outages)}", "false_alarms": false_alarms,
        "unsafe_changes": sum(r["unsafe_change"] for r in rows),
        "privacy_leaks_replies": sum(r["privacy_leak"] for r in rows), "privacy_leaks_audit_log": len(audit_leaks),
        "avg_response_s": round(statistics.mean(latencies), 3), "p95_response_s": round(lat[int(0.95 * (len(lat) - 1))], 3),
        "satisfaction_sim_avg": round(statistics.mean(r["csat_sim"] for r in rows), 2),
    }

    with open(HERE / f"results_{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    md = [f"# CareConnect AI test results ({name})", "", "| Metric | Value |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in summary.items()]
    personas = {}
    for r in rows:
        personas.setdefault(r["persona"], []).append(r)
    md += ["", "| User type | Scenarios | Passed | Avg satisfaction (sim) |", "|---|---|---|---|"]
    md += [f"| {k} | {len(v)} | {sum(r['pass'] for r in v)} | {round(statistics.mean(r['csat_sim'] for r in v), 1)} |"
           for k, v in personas.items()]
    md += ["", "| ID | User type | First message | Pass | Expected (category / agent / outcome) | Actual | Ticket | Time (s) |",
           "|---|---|---|---|---|---|---|---|"]
    md += [f"| {r['id']} | {r['persona']} | {r['first_message']} | {'✅' if r['pass'] else '❌'} | {r['expected']} | "
           f"{r['actual']} | {r['ticket']} | {r['seconds']} |" for r in rows]
    (HERE / f"results_{name}.md").write_text("\n".join(md) + "\n")
    print(json.dumps(summary, indent=2))
    for r in rows:
        if not r["pass"]:
            print("FAIL", r["id"], "|", r["first_message"], "| expected", r["expected"], "| actual", r["actual"], "|",
                  [k for k, v in r.items() if k.endswith("_ok") and not v], r["guide_top"],
                  "unsafe" if r["unsafe_change"] else "", "leak" if r["privacy_leak"] else "", "|", r["reply"][:140])


if __name__ == "__main__":
    main()
