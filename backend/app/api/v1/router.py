from fastapi import APIRouter

from app.api.v1.routes import agent, assets, episodes, health, media, projects, scripts, workflows

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(agent.router)
api_router.include_router(projects.router)
api_router.include_router(scripts.router)
api_router.include_router(episodes.router)
api_router.include_router(assets.router)
api_router.include_router(media.router)
api_router.include_router(workflows.router)
