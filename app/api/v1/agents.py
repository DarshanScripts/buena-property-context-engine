from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.config import Settings, get_settings
from app.schemas.agents import (
    AuditLogResponse,
    ChatRequest,
    ChatResponse,
    IntakeRequest,
    IntakeResponse,
    PatchRequest,
    PatchResponse,
    ToolListResponse,
)
from app.schemas.buildings import BuildingId as BuildingIdStr
from app.services.agent_supervisor import PropertyAgentSupervisor

router = APIRouter()

BuildingId = Annotated[BuildingIdStr, Path(description="Canonical building id, e.g. HAUS-12")]


def get_supervisor(settings: Annotated[Settings, Depends(get_settings)]) -> PropertyAgentSupervisor:
    return PropertyAgentSupervisor(output_dir=settings.output_dir)


@router.get("/tools")
async def list_agent_tools(
    supervisor: Annotated[PropertyAgentSupervisor, Depends(get_supervisor)],
) -> ToolListResponse:
    return ToolListResponse(tools=supervisor.tool_names())


@router.post("/chat")
async def chat_with_context(
    payload: ChatRequest,
    supervisor: Annotated[PropertyAgentSupervisor, Depends(get_supervisor)],
) -> ChatResponse:
    return await supervisor.chat(payload.building_id, payload.question)


@router.post("/intake")
async def intake_resource(
    payload: IntakeRequest,
    supervisor: Annotated[PropertyAgentSupervisor, Depends(get_supervisor)],
) -> IntakeResponse:
    return await supervisor.intake(
        building_id=payload.building_id,
        resource_name=payload.resource_name,
        resource_kind=payload.resource_kind,
        content=payload.content,
        notes=payload.notes,
        apply=payload.apply,
    )


@router.post("/patch")
async def patch_context(
    payload: PatchRequest,
    supervisor: Annotated[PropertyAgentSupervisor, Depends(get_supervisor)],
) -> PatchResponse:
    return await supervisor.patch(
        building_id=payload.building_id,
        target_section=payload.target_section,
        content=payload.content,
        reason=payload.reason,
        apply=payload.apply,
    )


@router.get("/audit/{building_id}")
async def agent_audit(
    building_id: BuildingId,
    supervisor: Annotated[PropertyAgentSupervisor, Depends(get_supervisor)],
) -> AuditLogResponse:
    return await supervisor.audit(building_id)
