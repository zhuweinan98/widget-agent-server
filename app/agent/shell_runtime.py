from __future__ import annotations

import json
import logging
import re
import shlex
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from app.agent.agent_trace import RequestTrace
from app.agent.http_runtime import _allowlist_hosts
from app.config import PROJECT_ROOT, SKILLS_DIR

logger = logging.getLogger(__name__)

_ALLOWED_BINARIES = frozenset({"curl", "python3"})
_FORBIDDEN_SHELL = re.compile(r"[;|&`$<>\n\r]")
_URL_RE = re.compile(r"https?://[^\s\"']+", re.IGNORECASE)
_SAFE_ARG_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class ShellRuntime:
    MAX_OUTPUT_BYTES = 100 * 1024
    TIMEOUT_SEC = 30

    @staticmethod
    def run(command: str, trace: RequestTrace | None = None) -> str:
        cmd = (command or "").strip()
        if not cmd:
            return json.dumps({"error": "command 不能为空"}, ensure_ascii=False)

        if _FORBIDDEN_SHELL.search(cmd):
            msg = json.dumps(
                {"error": "command 含不允许的 shell 元字符"},
                ensure_ascii=False,
            )
            if trace:
                trace.emit("[Tool] run_shell | 拒绝 | 非法字符")
            return msg

        try:
            parts = shlex.split(cmd)
        except ValueError as e:
            return json.dumps({"error": f"无法解析 command: {e}"}, ensure_ascii=False)

        if not parts:
            return json.dumps({"error": "command 为空"}, ensure_ascii=False)

        binary = parts[0]
        if binary not in _ALLOWED_BINARIES:
            return json.dumps(
                {
                    "error": f"仅允许: {', '.join(sorted(_ALLOWED_BINARIES))}",
                    "got": binary,
                },
                ensure_ascii=False,
            )

        if binary == "curl":
            err = ShellRuntime._validate_curl_urls(cmd, trace)
            if err:
                return err
            argv = parts
            cwd = str(PROJECT_ROOT)
        else:
            err, argv = ShellRuntime._build_python_argv(parts, trace)
            if err:
                return err
            cwd = str(PROJECT_ROOT)

        if trace:
            trace.emit(f"[Tool] run_shell | 开始 | {binary} …")

        try:
            result = subprocess.run(
                argv,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=ShellRuntime.TIMEOUT_SEC,
            )
            if result.returncode != 0:
                err = (result.stderr or "").strip()[:500]
                msg = json.dumps(
                    {"error": f"退出码 {result.returncode}", "stderr": err},
                    ensure_ascii=False,
                )
                if trace:
                    trace.emit(f"[Tool] run_shell | 失败 | code={result.returncode}")
                return msg

            output = result.stdout or ""
            encoded = output.encode("utf-8")
            if len(encoded) > ShellRuntime.MAX_OUTPUT_BYTES:
                output = (
                    output.encode("utf-8")[: ShellRuntime.MAX_OUTPUT_BYTES].decode(
                        "utf-8", errors="ignore"
                    )
                    + "\n...[输出已截断]"
                )

            if trace:
                trace.emit(f"[Tool] run_shell | 完成 | 约 {len(output)} 字符")
            return output
        except subprocess.TimeoutExpired:
            msg = json.dumps({"error": "命令执行超时（30s）"}, ensure_ascii=False)
            if trace:
                trace.emit("[Tool] run_shell | 超时")
            return msg
        except Exception as e:
            msg = json.dumps({"error": str(e)}, ensure_ascii=False)
            if trace:
                trace.emit(f"[Tool] run_shell | 异常 | {type(e).__name__}")
            return msg

    @staticmethod
    def _validate_curl_urls(command: str, trace: RequestTrace | None) -> str | None:
        allowlist = _allowlist_hosts()
        for raw_url in _URL_RE.findall(command):
            host = (urlparse(raw_url).hostname or "").lower()
            if not host or host not in allowlist:
                msg = json.dumps(
                    {
                        "error": f"curl URL 主机不在白名单: {host or '(空)'}",
                        "allowlist": sorted(allowlist),
                    },
                    ensure_ascii=False,
                )
                if trace:
                    trace.emit(f"[Tool] run_shell | 拒绝 URL | {host}")
                return msg
        if not _URL_RE.search(command):
            return json.dumps(
                {"error": "curl 命令须包含 https URL"}, ensure_ascii=False
            )
        return None

    @staticmethod
    def _build_python_argv(
        parts: list[str], trace: RequestTrace | None
    ) -> tuple[str | None, list[str]]:
        if len(parts) < 2:
            return json.dumps(
                {"error": "python3 须指定 skills/.../scripts/*.py 路径"},
                ensure_ascii=False,
            ), []

        script_in = parts[1]
        script_path = Path(script_in)
        if not script_path.is_absolute():
            script_path = (PROJECT_ROOT / script_path).resolve()
        else:
            script_path = script_path.resolve()

        skills_root = SKILLS_DIR.resolve()
        try:
            script_path.relative_to(skills_root)
        except ValueError:
            msg = json.dumps(
                {"error": f"脚本须在 skills 目录下: {script_path}"},
                ensure_ascii=False,
            )
            if trace:
                trace.emit("[Tool] run_shell | 拒绝 | 路径越界")
            return msg, []

        if "scripts" not in script_path.parts or script_path.suffix != ".py":
            return json.dumps(
                {"error": "仅允许执行 skills/*/scripts/*.py"},
                ensure_ascii=False,
            ), []

        if not script_path.is_file():
            return json.dumps(
                {"error": f"脚本不存在: {script_path}"}, ensure_ascii=False
            ), []

        argv = ["python3", str(script_path)]
        for arg in parts[2:]:
            if not _SAFE_ARG_RE.fullmatch(arg):
                return json.dumps(
                    {"error": f"参数非法: {arg!r}"}, ensure_ascii=False
                ), []
            argv.append(arg)

        return None, argv
