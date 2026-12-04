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
        print("Ollama isn't running. Fix: in a terminal run `ollama serve` (Codespaces/Linux), "
              "or open the Ollama app (Mac/Windows). Install steps are in the README.")
ok, msg = llm.self_test()
print(("OK: " if ok else "Not using an AI writer: ") + msg)

if ok:
    # Speed check on a real guide answer, the same call the Knowledge Agent makes.
    import statistics
    from careconnect import agents, rag
    hit = rag.retrieve("How do I connect to the guest wifi?", k=1)[0].chunk
    prompt = f"GUIDE ({hit.doc} - {hit.section}):\n{hit.text}\n\nQUESTION: How do I connect to the guest wifi?"
    times = []
    for i in range(3):
        out = llm.chat(agents.WRITER_RULES, prompt)
        if not out:
            print(f"Run {i + 1}: no answer ({llm.last_error}). The chat would show the guide steps instead.")
            break
        times.append(llm.last_ms / 1000)
        print(f"Run {i + 1}: {times[-1]:.1f} s, grounded={llm.grounded(out, hit.text)}")
    if times:
        print(f"\nAverage AI-written answer: {statistics.mean(times):.1f} s (limit LLM_TIMEOUT={config.LLM_TIMEOUT:g} s)")
        print("Sample answer:\n" + out.strip())
        if statistics.mean(times) > 8:
            print("\nThis is slow for a live demo. Try a 4-core Codespace, or OLLAMA_MODEL=qwen2.5:0.5b, "
                  "or LLM_PROVIDER=none (answers straight from the guide, under 1 s).")
