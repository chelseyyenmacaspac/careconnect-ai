#!/usr/bin/env python3
"""Tells you, in plain words, whether the optional AI writer works and why not.

  python check_llm.py

The chatbot works without any AI writer: answers then come straight from the IT guide.
"""
import requests

from careconnect import config, llm

print(f"LLM_PROVIDER = {config.LLM_PROVIDER}")
if config.LLM_PROVIDER == "gemini":
    key = config.GEMINI_API_KEY
    print(f"GEMINI_API_KEY loaded: {'yes (' + key[:4] + '...)' if key else 'NO'}")
    if not key:
        print("Fix: create a file named .env next to app.py with the line GEMINI_API_KEY=your_key (no quotes, no spaces).")
    else:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": key}, timeout=20)
        if r.status_code != 200:
            print(f"Google rejected the key (HTTP {r.status_code}): {r.text[:200]}")
            print("Fix: make a new key at https://aistudio.google.com/apikey and paste it into .env")
        else:
            names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
            print(f"Key works. GEMINI_MODEL = {config.GEMINI_MODEL} -> {'available' if config.GEMINI_MODEL in names else 'NOT available'}")
            if config.GEMINI_MODEL not in names:
                print("Pick one of these for GEMINI_MODEL:", ", ".join(n for n in names if "flash" in n)[:400])
elif config.LLM_PROVIDER == "ollama":
    try:
        tags = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=5).json()
        have = [m["name"] for m in tags.get("models", [])]
        print(f"Ollama is running. Models: {have}")
        if not any(h.startswith(config.OLLAMA_MODEL) for h in have):
            print(f"Fix: run `ollama pull {config.OLLAMA_MODEL}`")
    except Exception:
        print("Ollama isn't running. Fix: install it from https://ollama.com/download and open the app.")
ok, msg = llm.self_test()
print(("OK: " if ok else "Not using an AI writer: ") + msg)
