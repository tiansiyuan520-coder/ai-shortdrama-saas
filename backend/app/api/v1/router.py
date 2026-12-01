from fastapi import APIRouter

from app.api.v1.routes import (
    agent,
    asset_content,
    assets,
    completeness,
    episodes,
    exports,
    governance,
    health,
    media,
    media_generation,
    production,
    professional,
    projects,
    scripts,
    story,
    storyboard,
    style_catalog,
    text_generation,
    video_generation,
    workflows,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(agent.router)
api_router.include_router(completeness.router)
api_router.include_router(projects.router)
api_router.include_router(style_catalog.router)
api_router.include_router(text_generation.router)
api_router.include_router(scripts.router)
api_router.include_router(episodes.router)
api_router.include_router(assets.router)
api_router.include_router(asset_content.router)
api_router.include_router(media.router)
api_router.include_router(media_generation.router)
api_router.include_router(video_generation.router)
api_router.include_router(exports.router)
api_router.include_router(workflows.router)
api_router.include_router(production.router)
api_router.include_router(story.router)
api_router.include_router(professional.router)
api_router.include_router(storyboard.router)
api_router.include_router(governance.router)
