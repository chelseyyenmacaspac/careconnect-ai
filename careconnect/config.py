"""Settings. Read from .env (or Streamlit secrets) so the API key loads the same way everywhere."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
GUIDE_DIR = DATA_DIR / "it_guide"
SYSTEMS_FILE = DATA_DIR / "hospital_systems.json"
AUDIT_LOG = ROOT / "logs" / "audit.jsonl"


def _load_env() -> None:
    """Load .env next to app.py. This was the old Gemini-key bug: the key was never loaded.
    Real environment variables win over .env; Streamlit secrets are used as a last resort."""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    secrets = ROOT / ".streamlit" / "secrets.toml"
    if secrets.exists():
        for line in secrets.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "none").lower()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")  # small enough for a CPU-only Codespace
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
# If the AI writer takes longer than this (seconds), the user gets the guide steps instead.
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))
# After a failure or timeout, skip the AI writer for this long so the chat never hangs twice in a row.
LLM_PAUSE_SECONDS = float(os.getenv("LLM_PAUSE_SECONDS", "120"))

# Knowledge agent: below this similarity there is "no match" (no guessing).
MIN_GUIDE_SCORE = float(os.getenv("MIN_GUIDE_SCORE", "0.30"))
# Intake: minimum similarity to trust the meaning-based classifier.
MIN_INTENT_SCORE = float(os.getenv("MIN_INTENT_SCORE", "0.35"))
# Vector store: chroma (default, real embeddings) | local (simple fallback, no downloads)
VECTOR_STORE = os.getenv("VECTOR_STORE", "chroma").lower()
