"""CareConnect AI: a multi-agent hospital IT support chatbot (class prototype).
All data is synthetic. Nothing here touches real hospital systems."""

# ChromaDB needs SQLite 3.35+. Some hosts (Streamlit Community Cloud) ship an older one,
# so swap in the bundled pysqlite3 build when the system copy is too old.
import sqlite3 as _sqlite3
import sys as _sys

if _sqlite3.sqlite_version_info < (3, 35, 0):
    try:
        import pysqlite3  # noqa: F401  (pysqlite3-binary in requirements.txt)
        _sys.modules["sqlite3"] = _sys.modules.pop("pysqlite3")
    except ImportError:
        pass  # chromadb will fail and rag.py falls back to the local TF-IDF store
