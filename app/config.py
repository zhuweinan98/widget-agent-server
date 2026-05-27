"""应用配置：路径与环境变量。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = Path(os.getenv("SKILLS_DIR", "skills"))
if not SKILLS_DIR.is_absolute():
    SKILLS_DIR = PROJECT_ROOT / SKILLS_DIR

SQLITE_PATH = os.getenv("SQLITE_PATH", str(PROJECT_ROOT / "data" / "widget_agent.db"))
CHECKPOINT_SQLITE_PATH = os.getenv(
    "CHECKPOINT_SQLITE_PATH", str(PROJECT_ROOT / "data" / "checkpoints.db")
)
API_KEY = os.getenv("API_KEY", "").strip()
