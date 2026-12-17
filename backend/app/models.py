"""Pydantic API schemas for SUTRA-Corp."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    mode: Literal["text", "voice"] = "text"
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"] = "PRO_ENTERPRISE"
    client_id: str = "default-user"
    session_id: str | None = None


class ChatSessionCreateRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=120)
    session_id: str | None = None


class VaultRestoreRequest(BaseModel):
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    discovered_formulas: list[dict[str, Any]] = Field(default_factory=list)


class FactUpsertRequest(BaseModel):
    subject: str = Field(..., min_length=1, max_length=120)
    relation: str = Field(default="HAS_VALUE", max_length=64)
    target: str | None = Field(default=None, max_length=120)
    value: float
    unit: str = Field(default="DIMLESS", max_length=32)
    source_tier: Literal["USER_PIN", "HW_SENSOR", "VERIFIED_FEED", "UNTRUSTED_CLIENT"] = "USER_PIN"
    weight: float | None = None
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"] = "PRO_ENTERPRISE"
    client_id: str = "default-user"


class SplitUpdateRequest(BaseModel):
    node_id: int = Field(..., ge=0)
    delta_lsb: int = Field(..., ge=-255, le=255)
    burst_count: int = Field(default=1, ge=1, le=500)
    simulated_hz: float = Field(default=1000.0, gt=0.0)


class RollbackRequest(BaseModel):
    steps: int = Field(default=1, ge=1, le=32)


class TierSwitchRequest(BaseModel):
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"]


class WorkerControlRequest(BaseModel):
    action: Literal["run_once", "run_self_practice", "run_public_research", "simulate_crash", "restart_all", "pause", "resume"]
    worker_name: str | None = None
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"] = "PRO_ENTERPRISE"


class Model3DGenerateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    expression: str = Field(..., min_length=1, max_length=400)
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"] = "PRO_ENTERPRISE"


class MediaImageUploadRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    subject: str = Field(..., min_length=1, max_length=120)
    image_b64: str = Field(..., min_length=16)
    attached_value: float | None = None
    attached_unit: str = "COUNT"
    source_tier: Literal["USER_PIN", "HW_SENSOR", "VERIFIED_FEED", "UNTRUSTED_CLIENT"] = "USER_PIN"
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"] = "PRO_ENTERPRISE"
    client_id: str = "default-user"
    simulate_ram_pct: float | None = None


class VideoFrameInput(BaseModel):
    timestamp_s: float = Field(..., ge=0.0)
    image_b64: str = Field(..., min_length=16)


class MediaVideoFramesRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    subject: str = Field(..., min_length=1, max_length=120)
    duration_sec: float = Field(default=1.0, gt=0.0)
    frames: list[VideoFrameInput] = Field(..., min_length=1, max_length=32)
    attached_value: float | None = None
    attached_unit: str = "SEC"
    source_tier: Literal["USER_PIN", "HW_SENSOR", "VERIFIED_FEED", "UNTRUSTED_CLIENT"] = "USER_PIN"
    tier: Literal["BASIC_FREE", "PRO_ENTERPRISE"] = "PRO_ENTERPRISE"
    client_id: str = "default-user"
    simulate_ram_pct: float | None = None


class MediaQueryMatchRequest(BaseModel):
    image_b64: str = Field(..., min_length=16)


class ChatResponseModel(BaseModel):
    status: str
    answer_text: str
    exact_value: str | None = None
    fp64_value: float | None = None
    unit: str | None = None
    zero_ulp: bool = True
    tokens_used_world_kb: int = 0
    zero_external_api_lock: bool = True
    latency_ms: float
    dual_path_trace: dict[str, Any]
    new_3d_model_id: str | None = None
