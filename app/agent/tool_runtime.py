from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from app.agent.agent_trace import RequestTrace
from app.agent.registry import SkillRegistry
from app.config import SKILLS_DIR

logger = logging.getLogger(__name__)


class ToolRuntime:
    MAX_OUTPUT_BYTES = 100 * 1024
    SCRIPT_TIMEOUT_SEC = 30

    @staticmethod
    def execute(skill_name: str, script: str, trace: RequestTrace | None = None) -> str:
        if "/" in script or ".." in script or "\\" in script:
            msg = json.dumps({"error": f"非法脚本名: {script}"}, ensure_ascii=False)
            if trace:
                trace.emit(f"[Tool] run_skill_script | 拒绝 | {script}")
            return msg

        skill = SkillRegistry.find(skill_name)
        if not skill:
            msg = json.dumps(
                {"error": f"Skill '{skill_name}' 不存在"}, ensure_ascii=False
            )
            if trace:
                trace.emit(f"[Tool] run_skill_script | Skill 不存在 | {skill_name}")
            return msg

        script_root = Path(skill.skill_dir)
        script_path = script_root / "scripts" / script

        if not script_path.is_file():
            msg = json.dumps(
                {"error": f"脚本不存在: {script_path}"}, ensure_ascii=False
            )
            if trace:
                trace.emit(f"[Tool] run_skill_script | 脚本不存在 | {script}")
            return msg

        if trace:
            trace.emit(f"[Tool] run_skill_script | 开始 | {skill_name}/{script}")

        try:
            result = subprocess.run(
                ["python3", str(Path("scripts") / script)],
                cwd=str(script_root),
                capture_output=True,
                text=True,
                timeout=ToolRuntime.SCRIPT_TIMEOUT_SEC,
            )
            if result.returncode != 0:
                err = (result.stderr or "").strip()[:500]
                msg = json.dumps(
                    {"error": f"脚本退出码 {result.returncode}", "stderr": err},
                    ensure_ascii=False,
                )
                if trace:
                    trace.emit(
                        f"[Tool] run_skill_script | 失败 | code={result.returncode}"
                    )
                return msg

            output = result.stdout or ""
            encoded = output.encode("utf-8")
            if len(encoded) > ToolRuntime.MAX_OUTPUT_BYTES:
                output = (
                    output.encode("utf-8")[: ToolRuntime.MAX_OUTPUT_BYTES].decode(
                        "utf-8", errors="ignore"
                    )
                    + "\n...[输出已截断]"
                )

            if trace:
                trace.emit(
                    f"[Tool] run_skill_script | 完成 | 约 {len(output)} 字符 | ok"
                )
            return output
        except subprocess.TimeoutExpired:
            msg = json.dumps({"error": "脚本执行超时（30s）"}, ensure_ascii=False)
            if trace:
                trace.emit("[Tool] run_skill_script | 超时")
            return msg
        except Exception as e:
            msg = json.dumps({"error": str(e)}, ensure_ascii=False)
            if trace:
                trace.emit(f"[Tool] run_skill_script | 异常 | {type(e).__name__}")
            return msg
