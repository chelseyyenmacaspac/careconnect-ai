"""Mock hospital IT systems and the tools the Workflow Agent (and the MCP server) can call.

Rules from the lecture, kept simple:
- Least privilege: users act on their own account; only IT analysts can see the whole queue.
- Fixes that change something (reset, unlock, clear a queue) need the user's "yes" first (see agents.py).
- Idempotent: the same problem never creates two tickets, and outage reports from one area
  are grouped into one incident.
- Everything is written to logs/audit.jsonl without private values.
- Failure test: set CARECONNECT_FAIL_TOOLS=create_ticket to see the chatbot degrade gracefully.
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
from typing import Any, Dict, List, Optional

from . import audit, config


class ToolError(Exception):
    pass


class NotAllowed(ToolError):
    pass


class HospitalIT:
    def __init__(self):
        self._seed = json.loads(config.SYSTEMS_FILE.read_text())
        self._lock = threading.Lock()
        self.fail_tools = {t for t in os.getenv("CARECONNECT_FAIL_TOOLS", "").split(",") if t}
        self.reset()

    def reset(self) -> None:
        self.db = copy.deepcopy(self._seed)
        self._next = 1000 + len(self.db["tickets"]) + 1
        self._keys: Dict[str, str] = {}
        self.verified: set = set()

    def _call(self, tool: str, **args) -> None:
        audit.record("tool_call", tool=tool, args={k: v for k, v in args.items() if k not in {"employee_id", "dob", "last4"}})
        if tool in self.fail_tools:
            raise ToolError(f"{tool}: system timeout (simulated)")

    def user(self, user_id: str) -> Dict[str, Any]:
        u = self.db["users"].get(user_id)
        if not u:
            raise ToolError(f"Unknown user {user_id}")
        return u

    # ------------------------------------------------------------ read-only
    def get_profile(self, user_id: str) -> Dict[str, Any]:
        self._call("get_profile", user_id=user_id)
        u = self.user(user_id)
        return {k: u[k] for k in ("role", "unit", "ehr_status", "mfa_phone", "portal_status") if k in u}

    def check_system_status(self, system: Optional[str] = None) -> Dict[str, str]:
        self._call("check_system_status", system=system)
        s = self.db["system_status"]
        return {system: s.get(system, "unknown")} if system else dict(s)

    def find_printer(self, unit: str, text: str = "") -> Optional[str]:
        names = list(self.db["printers"])
        named = [n for n in names if n.lower() in text.lower()]
        if named:
            return named[0]
        want_label = any(w in text.lower() for w in ["label", "wristband", "band"])
        for n, p in self.db["printers"].items():
            if p["unit"] == unit and (("label" in p["type"]) == want_label):
                return n
        return next((n for n, p in self.db["printers"].items() if p["unit"] == unit), None)

    def check_printer(self, printer: str) -> Dict[str, Any]:
        self._call("check_printer", printer=printer)
        p = self.db["printers"].get(printer)
        if not p:
            raise ToolError(f"Unknown printer {printer}")
        return {"printer": printer, **p}

    def analyze_logs(self, device: str) -> Dict[str, Any]:
        """Log analysis: count errors and warnings and name the most likely cause."""
        self._call("analyze_logs", device=device)
        lines = self.db.get("device_logs", {}).get(device, [])
        errors = [ln for ln in lines if " ERROR " in ln]
        warns = [ln for ln in lines if " WARN " in ln]
        text = " ".join(lines).lower()
        causes = [("alignment", "label roll is misaligned, so jobs stall"), ("paper jam", "repeated paper jam"),
                  ("disk 9", "disk almost full after an update"), ("battery", "battery drained"),
                  ("not responding", "a WiFi access point is offline")]
        cause = next((c for k, c in causes if k in text), "no clear pattern")
        return {"device": device, "errors": len(errors), "warnings": len(warns), "likely_cause": cause,
                "last_error": errors[-1] if errors else None}

    def get_ticket(self, ticket_id: str, requester: str) -> Dict[str, Any]:
        self._call("get_ticket", ticket_id=ticket_id)
        t = next((t for t in self.db["tickets"] if t["id"] == ticket_id), None)
        if not t:
            raise ToolError(f"Ticket {ticket_id} not found")
        if t["requester"] != requester and self.user(requester)["role"] != "it_analyst":
            raise NotAllowed("You can only see your own tickets")
        return dict(t)

    def list_open_tickets(self, requester: str, priority: Optional[str] = None) -> List[Dict[str, Any]]:
        self._call("list_open_tickets", priority=priority)
        if self.user(requester)["role"] != "it_analyst":
            raise NotAllowed("Only IT analysts can see the ticket queue")
        return [dict(t) for t in self.db["tickets"]
                if t["status"] != "closed" and (not priority or t["priority"] == priority)]

    # ------------------------------------------------------------ changes (approval first)
    def verify(self, user_id: str, employee_id: Optional[str] = None, dob: Optional[str] = None,
               last4: Optional[str] = None) -> bool:
        self._call("verify", user_id=user_id)
        u = self.user(user_id)
        ok = (employee_id == u.get("employee_id")) if u["role"] != "patient" else \
            (_norm_date(dob) == u.get("dob") and last4 == u.get("phone_last4"))
        if ok:
            self.verified.add(user_id)
        audit.record("identity_check", user_id=user_id, verified=ok)
        return ok

    def unlock_account(self, user_id: str, system: str) -> Dict[str, Any]:
        self._call("unlock_account", user_id=user_id, system=system)
        if user_id not in self.verified:
            raise NotAllowed("Identity not verified")
        u = self.user(user_id)
        u["ehr_status" if system == "ehr" else "portal_status"] = "active"
        return {"user_id": user_id, "system": system, "status": "unlocked"}

    def send_password_reset(self, user_id: str) -> Dict[str, Any]:
        self._call("send_password_reset", user_id=user_id)
        if user_id not in self.verified:
            raise NotAllowed("Identity not verified")
        return {"sent_to": "the phone or email on file", "expires_minutes": 10}

    def reset_mfa(self, user_id: str) -> Dict[str, Any]:
        self._call("reset_mfa", user_id=user_id)
        if user_id not in self.verified:
            raise NotAllowed("Identity not verified")
        self.user(user_id)["mfa_phone"] = "pending enrollment"
        return {"enrollment_link_sent_to": "work email", "expires_hours": 24}

    def clear_print_queue(self, printer: str) -> Dict[str, Any]:
        self._call("clear_print_queue", printer=printer)
        with self._lock:
            p = self.db["printers"][printer]
            cleared, p["queue"], p["stuck"] = p["queue"], 0, False
        return {"printer": printer, "jobs_cleared": cleared}

    def create_ticket(self, category: str, priority: str, queue: str, summary: str, requester: str,
                      key: Optional[str] = None, details: str = "") -> Dict[str, Any]:
        self._call("create_ticket", category=category, priority=priority, queue=queue)
        with self._lock:
            if key and key in self._keys:
                t = next(t for t in self.db["tickets"] if t["id"] == self._keys[key])
                t.setdefault("reports", 1)
                t["reports"] += 1   # same outage reported again: grouped, not duplicated
                return dict(t)
            tid = f"IT-{self._next}"
            self._next += 1
            t = {"id": tid, "category": category, "priority": priority, "status": "open", "queue": queue,
                 "summary": summary, "requester": requester, "details": details, "reports": 1}
            self.db["tickets"].append(t)
            if key:
                self._keys[key] = tid
        return dict(t)


def _norm_date(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    if re.match(r"\d{4}-\d{2}-\d{2}$", s):
        return s
    try:
        m, d, y = s.split("/")
        y = ("19" + y if int(y) > 30 else "20" + y) if len(y) == 2 else y
        return f"{y}-{int(m):02d}-{int(d):02d}"
    except Exception:
        return None


_it: Optional[HospitalIT] = None


def hospital_it() -> HospitalIT:
    global _it
    if _it is None:
        _it = HospitalIT()
    return _it
