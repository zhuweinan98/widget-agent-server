from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Body, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.agent.agent_trace import RequestTrace, preview_text
from app.agent.engine import AgentEngine
from app.agent.registry import SkillRegistry
from app.models import (
    ChatMessageItem,
    ChatRequest,
    ChatResponse,
    ChatSessionSummary,
    ChatTurnRequest,
    SkillMetadata,
    WidgetResult,
)

logger = logging.getLogger("app.api")
router = APIRouter(prefix="/api/v1")

_agent_engine: AgentEngine | None = None
_store = None


def init_controller(engine: AgentEngine, store) -> None:
    global _agent_engine, _store
    _agent_engine = engine
    _store = store


def _engine() -> AgentEngine:
    assert _agent_engine is not None
    return _agent_engine


def _db():
    assert _store is not None
    return _store


@router.post("/widget/run", response_model=WidgetResult)
async def widget_run(req: ChatRequest) -> WidgetResult:
    trace = RequestTrace.mvp()
    trace.log_request_start(
        "POST /widget/run", user_id=req.user_id, message=req.message
    )
    result = await _engine().run_widget(req.user_id, req.message, trace)
    logger.info(
        "widget_run done user_id=%s status=%s title=%r",
        req.user_id,
        result.status,
        preview_text(result.title, max_len=40),
    )
    return result


@router.post("/chat", response_model=ChatResponse)
async def chat_turn(req: ChatTurnRequest) -> ChatResponse:
    trace = RequestTrace.mvp()
    trace.log_request_start(
        "POST /chat",
        user_id=req.user_id,
        session_id=req.session_id,
        message=req.message,
    )
    result = await _engine().run_chat(
        req.user_id, req.message, trace, session_id=req.session_id
    )
    logger.info(
        "chat_turn done user_id=%s session_id=%s status=%s",
        req.user_id,
        result.session_id,
        result.status,
    )
    return result


@router.get("/chat/sessions", response_model=list[ChatSessionSummary])
async def list_chat_sessions(
    user_id: str = Query(...), limit: int = Query(50, ge=1, le=200)
) -> list[ChatSessionSummary]:
    rows = _db().list_chat_sessions(user_id, limit=limit)
    logger.info("list_chat_sessions user_id=%s count=%d", user_id, len(rows))
    return [
        ChatSessionSummary(
            session_id=r.session_id,
            title=r.title,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.get(
    "/chat/sessions/{session_id}/messages", response_model=list[ChatMessageItem]
)
async def list_chat_messages(
    session_id: str,
    user_id: str = Query(...),
    limit: int = Query(200, ge=1, le=500),
) -> list[ChatMessageItem]:
    if _db().get_chat_session(user_id, session_id) is None:
        logger.warning(
            "list_chat_messages 404 user_id=%s session_id=%s", user_id, session_id
        )
        raise HTTPException(status_code=404, detail="会话不存在或无权访问")
    rows = _db().list_chat_messages(session_id, limit=limit)
    logger.info(
        "list_chat_messages user_id=%s session_id=%s count=%d",
        user_id,
        session_id,
        len(rows),
    )
    return [
        ChatMessageItem(
            id=r.id,
            role=r.role,
            content=r.content,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.delete("/chat/sessions/{session_id}")
async def delete_chat_session(
    session_id: str, user_id: str = Query(...)
) -> dict:
    ok = await _engine().delete_chat_session(user_id, session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在或无权访问")
    logger.info("delete_chat_session user_id=%s session_id=%s", user_id, session_id)
    return {"ok": True, "session_id": session_id}


def _stream_response(
    coro_factory,
    *,
    route: str,
    user_id: str,
    message: str,
    session_id: str | None = None,
) -> StreamingResponse:
    q: asyncio.Queue[str] = asyncio.Queue()
    trace = RequestTrace.mvp(stream_queue=q)
    trace.log_request_start(
        route,
        user_id=user_id,
        session_id=session_id,
        message=message,
    )
    logger.info("%s SSE 连接建立 request_id=%s", route, trace.request_id)

    async def run():
        return await coro_factory(trace)

    task = asyncio.create_task(run())

    def _trace_event(line: str) -> str:
        return (
            f"event: trace\ndata: "
            f"{json.dumps({'line': line}, ensure_ascii=False)}\n\n"
        )

    async def gen():
        trace_lines = 0
        try:
            while True:
                try:
                    line = await asyncio.wait_for(q.get(), timeout=0.05)
                    trace_lines += 1
                    yield _trace_event(line)
                except asyncio.TimeoutError:
                    if task.done():
                        break
            while True:
                try:
                    line = q.get_nowait()
                except asyncio.QueueEmpty:
                    break
                trace_lines += 1
                yield _trace_event(line)

            result = await task
            status = getattr(result, "status", "ok")
            logger.info(
                "%s SSE 结束 request_id=%s trace_lines=%d status=%s",
                route,
                trace.request_id,
                trace_lines,
                status,
            )
            yield f"event: result\ndata: {result.model_dump_json()}\n\n"
        except Exception as e:
            logger.exception(
                "%s SSE 失败 request_id=%s trace_lines=%d",
                route,
                trace.request_id,
                trace_lines,
            )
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


@router.post("/widget/run/stream")
async def widget_run_stream(req: ChatRequest) -> StreamingResponse:
    return _stream_response(
        lambda trace: _engine().run_widget(req.user_id, req.message, trace),
        route="POST /widget/run/stream",
        user_id=req.user_id,
        message=req.message,
    )


@router.post("/chat/stream")
async def chat_stream(req: ChatTurnRequest) -> StreamingResponse:
    return _stream_response(
        lambda trace: _engine().run_chat(
            req.user_id, req.message, trace, session_id=req.session_id
        ),
        route="POST /chat/stream",
        user_id=req.user_id,
        message=req.message,
        session_id=req.session_id,
    )


@router.get("/skills", response_model=list[SkillMetadata])
async def list_skills() -> list[SkillMetadata]:
    return [
        SkillMetadata(name=s.name, description=s.description)
        for s in SkillRegistry.all()
    ]


@router.get("/user/profile")
async def get_profile(user_id: str = Query(...)) -> dict:
    return _db().get_user_profile(user_id)


@router.put("/user/profile")
async def put_profile(
    user_id: str = Query(...), profile: dict = Body(...)
) -> dict:
    _db().save_user_profile(user_id, profile)
    return {"ok": True}


@router.patch("/user/profile")
async def patch_profile(
    user_id: str = Query(...), patch: dict = Body(...)
) -> dict:
    _db().update_user_profile(user_id, patch)
    return {"ok": True}
