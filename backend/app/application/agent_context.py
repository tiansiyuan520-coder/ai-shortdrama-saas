from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.agent_business_links import (
    get_run_context_snapshot,
    list_session_contexts,
)
from app.core.config import Settings
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.database_models import (
    AgentMessage,
    AgentRun,
    AgentSession,
    AgentStep,
    Project,
)


@dataclass(frozen=True)
class AgentContextSnapshot:
    project_summary: dict[str, Any]
    conversation: list[dict[str, Any]]
    prior_results: list[dict[str, Any]]
    selected_skills: list[dict[str, Any]]
    sources: list[str]
    approximate_chars: int


class ContextProvider:
    def __init__(self, settings: Settings, skill_registry: SkillRegistry) -> None:
        self.settings = settings
        self.skill_registry = skill_registry

    async def build(
        self,
        session: AsyncSession,
        agent_session: AgentSession,
        run: AgentRun,
        selected_skill_ids: list[str],
    ) -> AgentContextSnapshot:
        project = await session.get(Project, agent_session.project_id)
        contexts = await list_session_contexts(session, agent_session.id)
        run_snapshot = await get_run_context_snapshot(session, run.id, agent_session.project_id)
        project_summary = (
            {
                "id": str(project.id),
                "name": project.name,
                "genre": project.genre,
                "style": project.style,
                "target_audience": project.target_audience,
                "planned_episode_count": project.planned_episode_count,
                "episode_duration_seconds": project.episode_duration_seconds,
                "status": project.status,
                "production_type": agent_session.production_type,
                "generation_route": agent_session.generation_route,
                "capability_status": agent_session.capability_status,
                "contexts": [context.model_dump(mode="json") for context in contexts],
                "run_context_snapshot": (
                    run_snapshot.model_dump(mode="json") if run_snapshot is not None else None
                ),
            }
            if project is not None
            else {"id": str(agent_session.project_id), "name": "当前项目"}
        )
        messages = list(
            (
                await session.scalars(
                    select(AgentMessage)
                    .where(AgentMessage.session_id == agent_session.id)
                    .order_by(AgentMessage.created_at.desc())
                    .limit(20)
                )
            ).all()
        )
        conversation = [
            {
                "role": message.role,
                "content": message.content[:4_000],
                "created_at": message.created_at.isoformat(),
            }
            for message in reversed(messages)
        ]
        tool_steps = list(
            (
                await session.scalars(
                    select(AgentStep)
                    .where(
                        AgentStep.run_id == run.id,
                        AgentStep.step_type == "tool_call",
                        AgentStep.status == "succeeded",
                    )
                    .order_by(AgentStep.step_no)
                    .limit(20)
                )
            ).all()
        )
        prior_results = [
            {
                "step_no": step.step_no,
                "tool": step.input_summary.get("tool_id"),
                "result": step.output_summary,
            }
            for step in tool_steps
        ]
        allowed_skill_ids = set(agent_session.skill_allowlist)
        selected_skills: list[dict[str, Any]] = []
        for skill_id in selected_skill_ids[:3]:
            if skill_id not in allowed_skill_ids:
                continue
            resolved = await self.skill_registry.ensure_persisted(
                session,
                organization_id=agent_session.organization_id,
                project_id=agent_session.project_id,
                skill_id=skill_id,
            )
            references = "\n\n".join(
                f"## {name}\n{body}" for name, body in resolved.references.items()
            )
            selected_skills.append(
                {
                    "skill_id": skill_id,
                    "version": resolved.manifest.version,
                    "digest": resolved.content_digest,
                    "content": (resolved.body + "\n\n" + references)[:12_000],
                }
            )
        sources = ["system_policy", "project_summary", "session_context", "session_history"]
        if run_snapshot is not None:
            sources.append("run_context_snapshot")
        if selected_skills:
            sources.append("selected_skills")
        if prior_results:
            sources.append("tool_results")
        approximate = len(
            json.dumps(
                {
                    "project": project_summary,
                    "conversation": conversation,
                    "results": prior_results,
                    "skills": selected_skills,
                },
                ensure_ascii=False,
            )
        )
        if approximate > self.settings.agent_context_max_chars:
            conversation = conversation[-8:]
            prior_results = prior_results[-8:]
            selected_skills = selected_skills[:2]
            approximate = len(
                json.dumps(
                    {
                        "project": project_summary,
                        "conversation": conversation,
                        "results": prior_results,
                        "skills": selected_skills,
                    },
                    ensure_ascii=False,
                )
            )
        return AgentContextSnapshot(
            project_summary=project_summary,
            conversation=conversation,
            prior_results=prior_results,
            selected_skills=selected_skills,
            sources=sources,
            approximate_chars=approximate,
        )
