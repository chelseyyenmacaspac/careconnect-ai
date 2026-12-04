"""Optional AI writer. With LLM_PROVIDER=none (default) nothing is called and the
chatbot shows the approved guide text, so a missing or broken key never breaks the demo."""
from __future__ import annotations

import logging
from typing import Optional, Tuple

import requests

from . import config

log = logging.getLogger(__name__)
last_error: str = ""


def available() -> bool:
    return config.LLM_PROVIDER in {"ollama", "gemini"}


def chat(system: str, user: str, max_tokens: int = 400) -> Optional[str]:
    """Return the model's text, or None on any problem (the caller falls back to guide text)."""
    global last_error
    try:
        if config.LLM_PROVIDER == "ollama":
            r = requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=60, json={
                "model": config.OLLAMA_MODEL, "stream": False, "options": {"temperature": 0},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            r.raise_for_status()
            return r.json()["message"]["content"]
        if config.LLM_PROVIDER == "gemini":
            if not config.GEMINI_API_KEY:
                raise RuntimeError("GEMINI_API_KEY is empty: put it in .env next to app.py")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
            r = requests.post(url, timeout=30, headers={"x-goog-api-key": config.GEMINI_API_KEY}, json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens}})
            if r.status_code != 200:
                raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
            parts = r.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
    except Exception as e:
        last_error = str(e)
        log.warning("AI writer unavailable (%s); showing guide text instead", e)
    return None


def self_test() -> Tuple[bool, str]:
    """Used by check_llm.py to explain exactly what is wrong."""
    if not available():
        return False, f"LLM_PROVIDER={config.LLM_PROVIDER!r}: no AI writer is on. That's fine; answers use the guide text."
    out = chat("Reply with the single word OK.", "Say OK.")
    if out:
        return True, f"{config.LLM_PROVIDER} works ({config.GEMINI_MODEL if config.LLM_PROVIDER == 'gemini' else config.OLLAMA_MODEL}): {out.strip()[:40]}"
    return False, last_error
