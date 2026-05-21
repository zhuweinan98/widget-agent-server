from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


def _normalize_v1_base(url: str) -> str:
    u = url.rstrip("/")
    return u if u.endswith("/v1") else f"{u}/v1"


def get_chat_model_client_info() -> dict:
    """
    返回 ChatOpenAI 所需 model / api_key / base_url / timeout。
    LLM_MODE=ollama | openai；off 时抛错。
    """
    mode = os.getenv("LLM_MODE", "openai").strip().lower()

    if mode == "ollama":
        base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip()
        model = os.getenv("OLLAMA_MODEL", "").strip()
        if not model:
            raise ValueError(
                "已设置 LLM_MODE=ollama，请配置 OLLAMA_MODEL（例如 qwen3:4b）"
            )
        timeout = float(os.getenv("OLLAMA_HTTP_TIMEOUT", "600").strip() or "600")
        return {
            "mode": "ollama",
            "model": model,
            "api_key": os.getenv("OLLAMA_API_KEY", "ollama").strip() or "ollama",
            "base_url": _normalize_v1_base(base),
            "timeout": timeout,
        }

    if mode == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ValueError("OPENAI_API_KEY 未配置")
        base = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com").strip()
        timeout = float(os.getenv("OPENAI_HTTP_TIMEOUT", "120").strip() or "120")
        return {
            "mode": "openai",
            "model": os.getenv("OPENAI_MODEL", "deepseek-chat"),
            "api_key": api_key,
            "base_url": _normalize_v1_base(base),
            "timeout": timeout,
        }

    raise ValueError(f"不支持的 LLM_MODE: {mode}（请设为 openai 或 ollama）")
