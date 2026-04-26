from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.buildings import BuildingId

AgentIntent = Literal[
    "financial_anomaly",
    "owner_lookup",
    "maintenance_topic",
    "service_provider",
    "context_writer",
    "resource_intake",
    "general_context",
]

AgentMode = Literal["read_only", "dry_run", "write"]


class AgentActionPlan(BaseModel):
    agent: str
    intent: AgentIntent
    mode: AgentMode
    building_id: BuildingId
    objective: str
    tools: list[str]
    target_section: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    safety_checks: list[str]
    rollback: str


class ToolCallRecord(BaseModel):
    tool: str
    status: Literal["ok", "blocked", "error"]
    summary: str
    output: dict[str, Any] = Field(default_factory=dict)


class AgentAuditEvent(BaseModel):
    event_id: str
    created_at: str
    building_id: BuildingId
    agent: str
    intent: AgentIntent
    mode: AgentMode
    objective: str
    plan: AgentActionPlan
    tool_calls: list[ToolCallRecord]
    result_status: Literal["ok", "blocked", "error"]
    result_summary: str


class ChatRequest(BaseModel):
    building_id: BuildingId
    question: str


class ChatResponse(BaseModel):
    answer: str
    plan: AgentActionPlan
    tool_calls: list[ToolCallRecord]
    evidence_titles: list[str]


class IntakeRequest(BaseModel):
    building_id: BuildingId
    resource_name: str = "resource.txt"
    resource_kind: str = "text"
    content: str
    notes: str = ""
    apply: bool = False


class IntakeResponse(BaseModel):
    status: Literal["accepted", "rejected", "written", "dry_run"]
    reason: str
    plan: AgentActionPlan
    tool_calls: list[ToolCallRecord]
    patch_preview: str | None = None


class PatchRequest(BaseModel):
    building_id: BuildingId
    target_section: str
    content: str
    reason: str = "agent proposed update"
    apply: bool = False


class PatchResponse(BaseModel):
    status: Literal["dry_run", "written", "blocked"]
    reason: str
    plan: AgentActionPlan
    tool_calls: list[ToolCallRecord]
    patch_preview: str


class ToolListResponse(BaseModel):
    tools: list[str]


class AuditLogResponse(BaseModel):
    building_id: BuildingId
    events: list[AgentAuditEvent]
