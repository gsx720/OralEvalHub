import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROMPTS_DIR = BASE_DIR / "prompts" / "agents"
RUBRIC_PATH = BASE_DIR / "rubric" / "standards.json"

AGENT_MOCK = os.getenv("AGENT_MOCK", "1") == "1"
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
