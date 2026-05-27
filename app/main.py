"""AI 桌面任务平台 — FastAPI 后端入口。"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logging.getLogger("agent.trace").setLevel(logging.INFO)
logging.getLogger("app.api").setLevel(logging.INFO)
logging.getLogger("app.engine").setLevel(logging.INFO)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.agent.checkpoint import set_checkpointer
from app.agent.engine import AgentEngine
from app.agent.llm_client import build_agent_graph
from app.agent.llm_config import get_chat_model_client_info
from app.agent.registry import SkillRegistry
from app.api.controllers import agent_controller
from app.config import API_KEY, CHECKPOINT_SQLITE_PATH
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

Path(CHECKPOINT_SQLITE_PATH).parent.mkdir(parents=True, exist_ok=True)


_startup_log = logging.getLogger("app.startup")


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = get_store()
    _startup_log.info("正在初始化 Checkpointer: %s", CHECKPOINT_SQLITE_PATH)
    async with AsyncSqliteSaver.from_conn_string(CHECKPOINT_SQLITE_PATH) as cp:
        await cp.setup()
        set_checkpointer(cp)
        _startup_log.info("Checkpointer 已就绪")
        graph = build_agent_graph(cp)
        engine = AgentEngine(store, graph, cp)
        SkillRegistry.scan()
        n_skills = len(SkillRegistry.all())
        _startup_log.info("SkillRegistry 已扫描: %d 个 Skill", n_skills)
        agent_controller.init_controller(engine, store)
        app.state.store = store
        app.state.agent_engine = engine
        _startup_log.info("AgentEngine 与 API 路由已注册")
        yield
    _startup_log.info("服务关闭，Checkpointer 连接已释放")


app = FastAPI(title="Widget Agent API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(AuthMiddleware)

app.include_router(agent_controller.router)

_STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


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
            "widget_run": "POST /api/v1/widget/run",
            "widget_stream": "POST /api/v1/widget/run/stream",
            "chat_turn": "POST /api/v1/chat",
            "chat_stream": "POST /api/v1/chat/stream",
            "chat_sessions": "GET /api/v1/chat/sessions",
            "chat_messages": "GET /api/v1/chat/sessions/{session_id}/messages",
            "chat_delete": "DELETE /api/v1/chat/sessions/{session_id}",
            "skills": "GET /api/v1/skills",
        },
    }
