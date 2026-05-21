"""AI 桌面任务平台 — FastAPI 后端入口。"""

from __future__ import annotations

import logging
import sys

from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logging.getLogger("agent.trace").setLevel(logging.INFO)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent.engine import AgentEngine
from app.agent.llm_config import get_chat_model_client_info
from app.agent.registry import SkillRegistry
from app.api.controllers import agent_controller
from app.config import API_KEY
from app.db.sqlite_store import get_store
from app.middleware import AuthMiddleware

if not API_KEY:
    print("错误: 环境变量 API_KEY 必填且非空", file=sys.stderr)
    sys.exit(1)

try:
    get_chat_model_client_info()
except ValueError as e:
    print(f"错误: LLM 配置无效 — {e}", file=sys.stderr)
    sys.exit(1)

app = FastAPI(title="Widget Agent API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(AuthMiddleware)

store = get_store()
agent_engine = AgentEngine(store)

SkillRegistry.scan()
agent_controller.init_controller(agent_engine, store)
app.include_router(agent_controller.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


_STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/test")
def test_page() -> FileResponse:
    """浏览器测试页（无需 curl）。"""
    return FileResponse(_STATIC_DIR / "test.html")


@app.get("/")
def root() -> dict:
    return {
        "service": "widget-agent-server",
        "test_page": "/test",
        "docs": "/docs",
        "skills": len(SkillRegistry.all()),
        "endpoints": {
            "chat": "POST /api/v1/agent/chat",
            "chat_stream": "POST /api/v1/agent/chat/stream",
            "skills": "GET /api/v1/skills",
        },
    }
