from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class LiveResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    timestamp: datetime


class DependencyHealth(BaseModel):
    status: Literal["up", "down"]
    latency_ms: float | None = None


class HealthResponse(BaseModel):
    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    dependencies: dict[str, DependencyHealth]
