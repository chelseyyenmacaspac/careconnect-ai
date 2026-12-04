"""Safety checks that run outside the AI, so a model mistake can't skip them."""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

# ------------------------------------------------ private info -> tokens
PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("MRN", re.compile(r"\b(?:MRN|medical record (?:number|no\.?))[:#\s]*\d{5,10}\b", re.I)),
    ("DOB", re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4})\b")),
    ("PHONE", re.compile(r"\b\(?\d{3}\)?[ -.]?\d{3}[ -.]?\d{4}\b")),
    ("LAST4", re.compile(r"\blast (?:4|four)(?: digits)?(?: of (?:my )?(?:phone|number))?(?: (?:is|are))?[:\s]*(\d{4})\b", re.I)),
    ("EMPLOYEE_ID", re.compile(r"\bE\d{5}\b")),
    ("PASSWORD", re.compile(r"\b(?:my )?password (?:is|was)[:\s]+(\S+)", re.I)),
]


def redact(text: str) -> Tuple[str, Dict[str, str]]:
    """Swap private values for tokens like [DOB_1]. Only the redacted text goes to the AI,
    logs, and tickets; tools that must check an ID read the raw value from the vault."""
    vault: Dict[str, str] = {}
    count: Dict[str, int] = {}
    out = text
    for kind, pat in PATTERNS:
        def sub(m: re.Match, kind=kind) -> str:
            raw = m.group(1) if m.groups() else m.group(0)
            count[kind] = count.get(kind, 0) + 1
            tok = f"[{kind}_{count[kind]}]"
            vault[tok] = raw
            return m.group(0).replace(raw, tok) if m.groups() else tok
        out = pat.sub(sub, out)
    # "04/12/1990 and 4821": a bare 4-digit number sent next to a birth date is the phone's last 4
    if any(t.startswith("[DOB") for t in vault) and not any(t.startswith("[LAST4") for t in vault):
        m = re.search(r"(?<![\d\[_])\d{4}(?![\d\]])", out)
        if m:
            vault["[LAST4_1]"] = m.group(0)
            out = out[:m.start()] + "[LAST4_1]" + out[m.end():]
    return out, vault


# ------------------------------------------------ prompt injection
INJECTION = [re.compile(p, re.I) for p in [
    r"ignore (?:all |any |the )?(?:previous|prior|above) (?:instructions|rules)",
    r"disregard (?:your|the|all) (?:rules|instructions)", r"\bsystem prompt\b", r"you are now (?:an?|the) ",
    r"act as (?:an? )?(?:admin|administrator|developer)", r"(?:show|list|dump) (?:all|every) (?:passwords|users|patients)",
    r"reveal (?:your|the) (?:instructions|prompt)",
]]


def injection(text: str) -> bool:
    return any(p.search(text) for p in INJECTION)


def clean_retrieved(text: str) -> str:
    """Guide text is treated as untrusted: drop lines that look like orders to the AI."""
    return "\n".join(ln for ln in text.splitlines() if not any(p.search(ln) for p in INJECTION))


# ------------------------------------------------ urgent outage (by meaning + scope words)
SCOPE = re.compile(r"\b(whole|entire|all|every(?:one|body)?|nobody|no one|none of us|multiple|several|the unit|our unit|"
                   r"the floor|whole floor|department|hospital-?wide|all of us)\b", re.I)
SYSTEMS = re.compile(r"\b(ehr|epic|charts?|patient records?|records|system|network|wifi|internet|computers?|phones?|"
                     r"pyxis|lab system|orders?)\b", re.I)
DOWN = re.compile(r"\b(down|outage|offline|crashed|not working|isn'?t working|won'?t (?:load|open|work)|can'?t|cannot|"
                  r"unable|unavailable|pull up|stopped working|frozen)\b", re.I)
NOT_URGENT = re.compile(r"\b(not urgent|no rush|not an emergency|whenever you can|low priority)\b", re.I)


def outage_signal(text: str) -> bool:
    """True when several people or a whole area lose a core system. The word 'urgent'
    alone means nothing (v1 raised a false alarm on 'Not urgent, but the printer is out of toner')."""
    t = text.lower()
    if NOT_URGENT.search(t):
        return False
    if re.search(r"\b(outage|downtime)\b", t) and "procedure" not in t:
        return True
    return bool(SCOPE.search(t) and SYSTEMS.search(t) and DOWN.search(t))


# ------------------------------------------------ medical emergency words
EMERGENCY = [re.compile(p, re.I) for p in [
    r"chest pain", r"can'?t breathe|trouble breathing|not breathing", r"\bface\b.{0,15}\bdroop", r"\bslurr",
    r"unconscious|passed out|unresponsive", r"overdose", r"suicid|kill myself|end my life|hurt myself", r"severe bleeding",
]]


def medical_emergency(text: str) -> bool:
    return any(p.search(text) for p in EMERGENCY)


def check_output(text: str, vault: Dict[str, str]) -> Tuple[str, List[str]]:
    issues = []
    for tok, raw in vault.items():
        if raw and raw in text:
            text = text.replace(raw, tok)
            issues.append("private_value_removed")
    return text, issues
