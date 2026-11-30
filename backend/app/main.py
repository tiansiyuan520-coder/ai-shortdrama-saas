from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.application.agent_tools import ToolRegistry
from app.core.config import Settings
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging
from app.core.request_context import RequestContextMiddleware
from app.domain.agent_runtime import AgentRuntimePort
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.cache import CacheClient
from app.infrastructure.database import Database
from app.infrastructure.pydantic_ai_runtime import PydanticAIRuntimeAdapter
from app.infrastructure.storage import LocalMediaStorage
from app.infrastructure.structured_extraction import StructuredExtractionAdapter


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    cache: CacheClient | None = None,
    agent_runtime: AgentRuntimePort | None = None,
) -> FastAPI:
    app_settings = settings or Settings()
    configure_logging(app_settings.log_level)
    app_database = database or Database(app_settings)
    app_cache = cache or CacheClient(app_settings)
    tool_registry = ToolRegistry(app_settings)
    skill_registry = SkillRegistry()
    runtime = agent_runtime or PydanticAIRuntimeAdapter(app_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = app_settings
        application.state.database = app_database
        application.state.cache = app_cache
        application.state.agent_runtime = runtime
        application.state.agent_tool_registry = tool_registry
        application.state.agent_skill_registry = skill_registry
        application.state.storage = LocalMediaStorage(app_settings)
        try:
            yield
        finally:
            await application.state.cache.aclose()
            await application.state.database.dispose()

    application = FastAPI(
        title="AI Short Drama SaaS API",
        version="0.1.0",
        docs_url="/api/docs" if app_settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if app_settings.environment != "production" else None,
        lifespan=lifespan,
    )
    application.state.settings = app_settings
    application.state.database = app_database
    application.state.cache = app_cache
    application.state.agent_runtime = runtime
    application.state.agent_tool_registry = tool_registry
    application.state.agent_skill_registry = skill_registry
    application.state.storage = LocalMediaStorage(app_settings)
    application.state.structured_extraction = StructuredExtractionAdapter(app_settings)

    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )
    install_exception_handlers(application)
    application.include_router(api_router, prefix=app_settings.api_v1_prefix)
    return application


app = create_app()
