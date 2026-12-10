"""Pydantic v2 common DTO envelopes and response helpers for ICT BMC OBRS v1.0."""

from typing import Any, Generic, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiErrorPayload(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ApiErrorEnvelope(BaseModel):
    error: ApiErrorPayload
    detail: str


class ApiEnvelope(BaseModel, Generic[T]):
    ok: bool = True
    data: T
    meta: dict[str, Any] = Field(default_factory=dict)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int = 50
    offset: int = 0


class HealthLiveResponse(BaseModel):
    status: str
    service: str
    version: str


class HealthReadyResponse(BaseModel):
    status: str
    database: str
    ticket_key_id: str


def ok(data: Any, **meta: Any) -> dict[str, Any]:
    return {"ok": True, "data": data, "meta": meta}
