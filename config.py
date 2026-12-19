"""Raksha AI settings loaded from environment variables (.env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

# --- Model provider ---
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")


def _default() -> str:
    if os.getenv("RAKSHA_MOCK") == "1":
        return "mock"
    return os.getenv("LLM_PROVIDER") or ("openai" if os.getenv("OPENAI_API_KEY") else "mock")


PROVIDER = _default()
MOCK = PROVIDER == "mock"


def scrub(text: str) -> str:
    """Remove the values of any configured keys from text before it is logged or shown."""
    for name, value in os.environ.items():
        if value and len(value) >= 8 and any(w in name.upper() for w in ("KEY", "TOKEN", "SECRET", "PASSWORD")):
            text = text.replace(value, f"<{name}>")
    return text


# --- Settings ---
TRACING = os.getenv("LANGSMITH_TRACING", "false").lower() == "true" and bool(os.getenv("LANGSMITH_API_KEY"))
os.environ["LANGSMITH_TRACING"] = "true" if TRACING else "false"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
TARGETS_FILE = ROOT / os.getenv("RAKSHA_TARGETS", "targets.yaml")
WORKSPACE = (ROOT / os.getenv("RAKSHA_WORKSPACE", "..")).resolve()
DB_PATH = ROOT / os.getenv("RAKSHA_DB", "data/raksha.db")
CHECKPOINT_PATH = ROOT / os.getenv("RAKSHA_CHECKPOINTS", "data/checkpoints.db")
REPORTS_DIR = ROOT / os.getenv("RAKSHA_REPORTS", "reports")
PACKS_DIR = ROOT / "packs"
DB_TIMEOUT = float(os.getenv("RAKSHA_DB_TIMEOUT", "5"))
LLM_JUDGE = os.getenv("RAKSHA_LLM_JUDGE", "auto")
TOOL_TIMEOUT = float(os.getenv("RAKSHA_TOOL_TIMEOUT", "600"))
ACTOR = os.getenv("RAKSHA_ACTOR", "user")
