from __future__ import annotations

import asyncio
import json
import logging

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Body, Query
from fastapi.responses import StreamingResponse

from app.agent.agent_trace import RequestTrace
from app.agent.engine import AgentEngine
from app.agent.registry import SkillRegistry
from app.models import ChatRequest, SkillMetadata, WidgetResult

router = APIRouter(prefix="/api/v1")

_agent_engine: AgentEngine | None = None
_store = None


def init_controller(engine: AgentEngine, store) -> None:
    global _agent_engine, _store
    _agent_engine = engine
    _store = store


@router.post("/agent/chat", response_model=WidgetResult)
async def chat(req: ChatRequest) -> WidgetResult:
    trace = RequestTrace.mvp()
    assert _agent_engine is not None
    return await _agent_engine.chat(req.user_id, req.message, trace)


@router.post("/agent/chat/stream")
async def chat_stream(req: ChatRequest) -> StreamingResponse:
    assert _agent_engine is not None
    q: asyncio.Queue[str] = asyncio.Queue()
    trace = RequestTrace.mvp(stream_queue=q)

    async def run() -> WidgetResult:
        return await _agent_engine.chat(req.user_id, req.message, trace)

    task = asyncio.create_task(run())

    def _trace_event(line: str) -> str:
        return (
            f"event: trace\ndata: "
            f"{json.dumps({'line': line}, ensure_ascii=False)}\n\n"
        )

    async def gen():
        try:
            while True:
                try:
                    line = await asyncio.wait_for(q.get(), timeout=0.05)
                    yield _trace_event(line)
                except asyncio.TimeoutError:
                    if task.done():
                        break
            # 任务已结束，排空队列里剩余的 trace（须捕获 asyncio.QueueEmpty）
            while True:
                try:
                    line = q.get_nowait()
                except asyncio.QueueEmpty:
                    break
                yield _trace_event(line)

            result = await task
            yield f"event: result\ndata: {result.model_dump_json()}\n\n"
        except Exception as e:
            logger.exception("chat/stream 失败")
            detail = str(e).strip() or f"{type(e).__name__}: 见服务端日志"
            yield (
                f"event: error\ndata: "
                f"{json.dumps({'detail': detail}, ensure_ascii=False)}\n\n"
            )

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.get("/skills", response_model=list[SkillMetadata])
async def list_skills() -> list[SkillMetadata]:
    return [
        SkillMetadata(name=s.name, description=s.description)
        for s in SkillRegistry.all()
    ]


@router.get("/user/profile")
async def get_profile(user_id: str = Query(...)) -> dict:
    assert _store is not None
    return _store.get_user_profile(user_id)


@router.put("/user/profile")
async def put_profile(
    user_id: str = Query(...), profile: dict = Body(...)
) -> dict:
    assert _store is not None
    _store.save_user_profile(user_id, profile)
    return {"ok": True}


@router.patch("/user/profile")
async def patch_profile(
    user_id: str = Query(...), patch: dict = Body(...)
) -> dict:
    assert _store is not None
    _store.update_user_profile(user_id, patch)
    return {"ok": True}
