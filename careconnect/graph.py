"""LangGraph wiring: which agent runs after which.

  START -> Intake -> (prompt injection) ------------------------> Guardrail ---+
                  -> (urgent, security, access, person...) ------> Escalation --+
                  -> (fix or ticket needed) -> Workflow -> Knowledge (steps) ---+--> Finalize -> END
                  -> (how-to question) ------> Knowledge -----------------------+

MemorySaver keeps each chat's memory under its thread_id (like a case file), which is also how
the Workflow agent can pause for "yes?" and pick up again on the next message.
"""
from __future__ import annotations

import time
import uuid
from typing import Any, Dict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from .agents import (after_intake, after_knowledge, after_workflow, escalation, finalize, guardrail, intake,
                     knowledge, workflow)
from .state import ChatState


def build_graph():
    g = StateGraph(ChatState)
    for name, fn in [("intake", intake), ("knowledge", knowledge), ("workflow", workflow),
                     ("escalation", escalation), ("guardrail", guardrail), ("finalize", finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", after_intake, ["guardrail", "escalation", "workflow", "knowledge"])
    g.add_conditional_edges("workflow", after_workflow, ["escalation", "knowledge", "finalize"])
    g.add_conditional_edges("knowledge", after_knowledge, ["escalation", "finalize"])
    g.add_edge("escalation", "finalize")
    g.add_edge("guardrail", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=MemorySaver())


NEW_TURN = {"parts": None, "actions": None, "trace": None, "escalate": "", "ticket": None, "needs_guide": False,
            "guide_hits": [], "guide_hint": "", "injection": False, "urgent": False}


class CareConnect:
    """Small wrapper used by app.py, cli.py, and the tests."""

    def __init__(self):
        self.graph = build_graph()

    @staticmethod
    def new_chat() -> str:
        return f"chat-{uuid.uuid4().hex[:8]}"

    def send(self, message: str, user_id: str, chat_id: str) -> Dict[str, Any]:
        cfg = {"configurable": {"thread_id": chat_id}}
        t0 = time.perf_counter()
        snap = self.graph.get_state(cfg)
        waiting = snap.next and any(t.interrupts for t in snap.tasks)
        if waiting:   # this message is the answer to a "yes?" question
            result = self.graph.invoke(Command(resume=message), cfg)
        else:
            turn = {**NEW_TURN, "message": message, "user_id": user_id}
            if not (snap.values and snap.values.get("outcome") == "needs_info"):
                turn["outcome"] = ""
            result = self.graph.invoke(turn, cfg)
        snap = self.graph.get_state(cfg)
        question = next((i.value for t in snap.tasks or [] for i in t.interrupts), None)
        return {
            "reply": question["question"] if question else result.get("reply", ""),
            "approval": question, "outcome": "awaiting_yes" if question else result.get("outcome"),
            "category": result.get("category"), "confidence": result.get("confidence"), "how": result.get("how"),
            "urgent": result.get("urgent"), "ticket": result.get("ticket"), "sources": result.get("guide_hits", []),
            "actions": result.get("actions", []), "trace": result.get("trace", []),
            "seconds": round(time.perf_counter() - t0, 3),
        }
