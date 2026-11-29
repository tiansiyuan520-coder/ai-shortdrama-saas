from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.infrastructure.database_models import AgentSkillVersion
from app.schemas.agent import AgentSkillRead


class SkillManifest(BaseModel):
    skill_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=120)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$", max_length=40)
    name: str = Field(min_length=1, max_length=160)
    summary: str = Field(min_length=1, max_length=2_000)
    source: str = Field(min_length=1, max_length=240)
    license: str = Field(min_length=1, max_length=80)
    required_tool_ids: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    schema_: str = Field(alias="schema")


@dataclass(frozen=True)
class ResolvedSkill:
    manifest: SkillManifest
    content_digest: str
    body: str
    references: dict[str, str]


class SkillRegistry:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or Path(__file__).resolve().parents[1] / "skills"
        self._skills = self._discover()

    def _discover(self) -> dict[str, tuple[Path, SkillManifest]]:
        discovered: dict[str, tuple[Path, SkillManifest]] = {}
        for manifest_path in sorted(self.base_dir.glob("*/manifest.yaml")):
            raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
            manifest = SkillManifest.model_validate(raw)
            if manifest.skill_id in discovered:
                raise RuntimeError(f"duplicate skill id: {manifest.skill_id}")
            discovered[manifest.skill_id] = (manifest_path.parent, manifest)
        return discovered

    def list_catalog(self) -> list[AgentSkillRead]:
        return [
            AgentSkillRead(
                skill_id=manifest.skill_id,
                version=manifest.version,
                name=manifest.name,
                summary=manifest.summary,
                source=manifest.source,
                license=manifest.license,
                content_digest=self._digest(skill_dir, manifest),
                required_tool_ids=manifest.required_tool_ids,
                references=manifest.references,
            )
            for skill_dir, manifest in self._skills.values()
        ]

    def _digest(self, skill_dir: Path, manifest: SkillManifest) -> str:
        paths = [
            skill_dir / "manifest.yaml",
            skill_dir / "SKILL.md",
            skill_dir / manifest.schema_,
            *(skill_dir / reference for reference in manifest.references),
        ]
        digest = sha256()
        for path in sorted(paths, key=lambda item: item.relative_to(skill_dir).as_posix()):
            relative = path.relative_to(skill_dir).as_posix().encode("utf-8")
            digest.update(len(relative).to_bytes(4, "big"))
            digest.update(relative)
            data = path.read_bytes()
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
        return digest.hexdigest()

    def load(self, skill_id: str, *, include_references: bool = True) -> ResolvedSkill:
        found = self._skills.get(skill_id)
        if found is None:
            raise ApiError(404, "AGENT_SKILL_NOT_FOUND", "Skill 不存在")
        skill_dir, manifest = found
        skill_root = skill_dir.resolve()
        body = (skill_root / "SKILL.md").read_text(encoding="utf-8")
        references: dict[str, str] = {}
        if include_references:
            for reference in manifest.references:
                path = (skill_root / reference).resolve()
                if skill_root not in path.parents:
                    raise RuntimeError(f"skill reference escapes package: {reference}")
                references[reference] = path.read_text(encoding="utf-8")
        return ResolvedSkill(
            manifest=manifest,
            content_digest=self._digest(skill_dir, manifest),
            body=body,
            references=references,
        )

    async def ensure_persisted(
        self,
        session: AsyncSession,
        *,
        organization_id: Any,
        project_id: Any,
        skill_id: str,
    ) -> ResolvedSkill:
        resolved = self.load(skill_id)
        existing = await session.scalar(
            select(AgentSkillVersion).where(
                AgentSkillVersion.organization_id == organization_id,
                AgentSkillVersion.project_id == project_id,
                AgentSkillVersion.skill_id == resolved.manifest.skill_id,
                AgentSkillVersion.version == resolved.manifest.version,
            )
        )
        if existing is not None:
            if existing.content_digest != resolved.content_digest:
                raise ApiError(
                    409,
                    "AGENT_SKILL_VERSION_IMMUTABLE",
                    "Skill 版本内容与已持久化摘要不一致",
                )
            return resolved
        session.add(
            AgentSkillVersion(
                organization_id=organization_id,
                project_id=project_id,
                skill_id=resolved.manifest.skill_id,
                version=resolved.manifest.version,
                name=resolved.manifest.name,
                summary=resolved.manifest.summary,
                content_digest=resolved.content_digest,
                source=resolved.manifest.source,
                license=resolved.manifest.license,
                manifest=resolved.manifest.model_dump(by_alias=True),
            )
        )
        await session.flush()
        return resolved
