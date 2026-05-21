from __future__ import annotations

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import API_KEY


_PUBLIC_PREFIXES = ("/health", "/test", "/static", "/docs", "/redoc", "/openapi.json")


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)
        path = request.url.path
        if path == "/" or any(
            path.startswith(p) for p in _PUBLIC_PREFIXES
        ):
            return await call_next(request)
        key = request.headers.get("X-API-Key", "")
        if key != API_KEY:
            raise HTTPException(status_code=401, detail="Unauthorized")
        return await call_next(request)
