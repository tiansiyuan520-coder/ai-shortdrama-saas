import asyncio
import logging

from app.application.agent_tools import ToolRegistry
from app.application.agent_worker import AgentRunWorker
from app.core.config import Settings
from app.core.logging import configure_logging
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.database import Database
from app.infrastructure.pydantic_ai_runtime import PydanticAIRuntimeAdapter

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    database = Database(settings)
    worker = AgentRunWorker(
        settings=settings,
        database=database,
        runtime=PydanticAIRuntimeAdapter(settings),
        tool_registry=ToolRegistry(settings),
        skill_registry=SkillRegistry(),
    )
    logger.info("agent worker started", extra={"worker_id": worker.worker_id})
    try:
        await worker.run_forever()
    finally:
        await database.dispose()


if __name__ == "__main__":
    asyncio.run(main())
