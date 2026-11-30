from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    app: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    services: dict[str, bool] = Field(
        description="Whether each external service has credentials configured."
    )


class LatencySummary(BaseModel):
    stages: dict[str, dict[str, float | int]]
