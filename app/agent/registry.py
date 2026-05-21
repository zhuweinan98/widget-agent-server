from __future__ import annotations

import logging
import os
from pathlib import Path

import yaml
from pydantic import BaseModel

from app.config import SKILLS_DIR

logger = logging.getLogger(__name__)


class SkillInfo(BaseModel):
    name: str
    description: str
    skill_dir: str
    instructions: str


class SkillRegistry:
    _skills: dict[str, SkillInfo] = {}
    _scanned: bool = False

    @classmethod
    def scan(cls, skills_dir: str | Path | None = None) -> list[SkillInfo]:
        if cls._scanned:
            return list(cls._skills.values())

        root = Path(skills_dir) if skills_dir else SKILLS_DIR
        cls._skills = {}

        if not root.is_dir():
            logger.warning("[SkillRegistry] skills 目录不存在: %s", root)
            cls._scanned = True
            return []

        for entry in sorted(root.iterdir()):
            if not entry.is_dir():
                continue
            skill_md = entry / "SKILL.md"
            if skill_md.is_file():
                info = cls._parse_skill_md(skill_md)
                if info is not None:
                    cls._skills[info.name] = info

        cls._scanned = True
        logger.info("[SkillRegistry] 已注册 %d 个 Skill", len(cls._skills))
        return list(cls._skills.values())

    @classmethod
    def _parse_skill_md(cls, path: Path) -> SkillInfo | None:
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as e:
            logger.warning("[SkillRegistry] 跳过 %s：读取失败 %s", path, e)
            return None

        parts = content.split("---", 2)
        if len(parts) < 3:
            logger.warning("[SkillRegistry] 跳过 %s：缺少 frontmatter", path)
            return None

        try:
            frontmatter = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError:
            logger.warning("[SkillRegistry] 跳过 %s：frontmatter YAML 解析失败", path)
            return None

        body = parts[2].strip()
        name = frontmatter.get("name")
        description = frontmatter.get("description")
        if not name or not description:
            logger.warning(
                "[SkillRegistry] 跳过 %s：缺少必填字段 name 或 description", path
            )
            return None

        return SkillInfo(
            name=str(name),
            description=str(description),
            skill_dir=str(path.parent),
            instructions=body,
        )

    @classmethod
    def all(cls) -> list[SkillInfo]:
        return list(cls._skills.values())

    @classmethod
    def find(cls, name: str) -> SkillInfo | None:
        return cls._skills.get(name)

    @classmethod
    def has_scripts(cls, name: str) -> bool:
        skill = cls.find(name)
        if not skill:
            return False
        scripts_dir = Path(skill.skill_dir) / "scripts"
        return scripts_dir.is_dir() and any(scripts_dir.glob("*.py"))
