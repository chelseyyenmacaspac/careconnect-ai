"""Optional AI writer. It rewrites the matched IT-guide section into short steps.

With LLM_PROVIDER=none (default) nothing is called and the chatbot shows the approved guide text.
With ollama or gemini, the guide text is still the fallback: if the model is not running, too slow,
or writes something that isn't in the guide, the user gets the guide steps instead. A broken or
slow model never breaks the chat.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Optional, Tuple

import requests

from . import config

log = logging.getLogger(__name__)
last_error: str = ""
last_ms: float = 0.0          # how long the last successful model call took
_paused_until: float = 0.0    # after a failure, skip the model for a short while (no repeated hangs)
_ollama_ok_at: float = 0.0    # last time we saw Ollama answer /api/tags


def available() -> bool:
    return config.LLM_PROVIDER in {"ollama", "gemini"}


def _pause(reason: str) -> None:
    global last_error, _paused_until
    last_error = reason
    _paused_until = time.time() + config.LLM_PAUSE_SECONDS
    log.warning("AI writer unavailable (%s); showing guide text for the next %ss", reason, config.LLM_PAUSE_SECONDS)


def _ollama_running() -> bool:
    """Fast check (about 1 s at most) so a stopped Ollama doesn't make the user wait for a timeout."""
    global _ollama_ok_at
    if time.time() - _ollama_ok_at < 30:
        return True
    try:
        requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=1).raise_for_status()
        _ollama_ok_at = time.time()
        return True
    except Exception:
        return False


def chat(system: str, user: str, max_tokens: int = 220) -> Optional[str]:
    """Return the model's text, or None on any problem (the caller falls back to guide text)."""
    global last_ms
    if not available() or time.time() < _paused_until:
        return None
    t0 = time.perf_counter()
    try:
        if config.LLM_PROVIDER == "ollama":
            if not _ollama_running():
                _pause(f"Ollama isn't running at {config.OLLAMA_URL}")
                return None
            r = requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=config.LLM_TIMEOUT, json={
                "model": config.OLLAMA_MODEL, "stream": False, "keep_alive": "60m",
                "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 2048},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            if r.status_code == 404:
                raise RuntimeError(f"model {config.OLLAMA_MODEL} not found: run `ollama pull {config.OLLAMA_MODEL}`")
            r.raise_for_status()
            out = r.json()["message"]["content"]
        elif config.LLM_PROVIDER == "gemini":
            if not config.GEMINI_API_KEY:
                raise RuntimeError("GEMINI_API_KEY is empty: put it in .env next to app.py")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
            r = requests.post(url, timeout=config.LLM_TIMEOUT, headers={"x-goog-api-key": config.GEMINI_API_KEY}, json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens}})
            if r.status_code != 200:
                raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
            parts = r.json()["candidates"][0]["content"]["parts"]
            out = "".join(p.get("text", "") for p in parts)
        else:
            return None
    except requests.Timeout:
        _pause(f"the model took longer than {config.LLM_TIMEOUT:g} s")
        return None
    except Exception as e:  # noqa: BLE001  any failure -> guide text
        _pause(str(e))
        return None
    last_ms = (time.perf_counter() - t0) * 1000
    return out


_NUMBER = re.compile(r"\d[\d\-().]{2,}\d")


def grounded(answer: str, guide_text: str) -> bool:
    """Cheap safety net against made-up facts: every phone number, extension or code in the answer
    must also appear in the guide section it was given."""
    digits = lambda s: re.sub(r"\D", "", s)  # noqa: E731
    guide = digits(guide_text)
    return all(digits(n) in guide for n in _NUMBER.findall(answer))


def warm_up() -> None:
    """Load the model into memory once (Ollama's first call is the slowest)."""
    if config.LLM_PROVIDER == "ollama":
        chat("Reply with the single word OK.", "Say OK.", max_tokens=3)


def self_test() -> Tuple[bool, str]:
    """Used by check_llm.py to explain exactly what is wrong."""
    if not available():
        return False, f"LLM_PROVIDER={config.LLM_PROVIDER!r}: no AI writer is on. That's fine; answers use the guide text."
    model = config.GEMINI_MODEL if config.LLM_PROVIDER == "gemini" else config.OLLAMA_MODEL
    out = chat("Reply with the single word OK.", "Say OK.", max_tokens=3)
    if out:
        return True, f"{config.LLM_PROVIDER} works ({model}): {out.strip()[:40]} in {last_ms:.0f} ms"
    return False, last_error
