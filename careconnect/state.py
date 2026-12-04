"""The one dictionary LangGraph passes from agent to agent."""
from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Optional, TypedDict


def add_or_reset(a: Optional[list], b: Optional[list]) -> list:
    """Agents add to these lists during a turn; None at the start of a turn clears them."""
    return [] if b is None else (a or []) + b


class ChatState(TypedDict, total=False):
    user_id: str                  # synthetic signed-in user, e.g. S-2001 (nurse Maria)
    message: str                  # raw text: never logged or sent to the AI
    clean_message: str            # private values replaced by tokens like [DOB_1]
    vault: Dict[str, str]         # token -> raw value, only for identity checks
    history: Annotated[List[Dict[str, str]], operator.add]   # memory per chat (thread_id)
    last_category: str            # remembered for "still not working, create a ticket"
    last_device: str

    category: str                 # Intake: printer, network, login, ... (17 kinds)
    confidence: float
    how: str                      # keywords | meaning | memory | rules
    urgent: bool
    injection: bool

    guide_hits: List[Dict[str, Any]]   # Knowledge: sources it used
    needs_guide: bool
    guide_hint: str               # extra words from Workflow, e.g. "label/wristband printer: roll misaligned"

    actions: Annotated[List[Dict[str, Any]], add_or_reset]  # Workflow: tool calls this turn
    escalate: str                 # reason for the Escalation agent, "" if none
    ticket: Optional[Dict[str, Any]]

    parts: Annotated[List[str], add_or_reset]               # pieces of the reply
    reply: str
    outcome: str                  # solved | ticket | urgent | needs_info | declined | blocked | no_match | handoff
    trace: Annotated[List[Dict[str, Any]], add_or_reset]
