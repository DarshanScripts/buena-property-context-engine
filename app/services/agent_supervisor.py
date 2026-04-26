from __future__ import annotations

from pathlib import Path

from app.schemas.agents import (
    AgentActionPlan,
    AuditLogResponse,
    ChatResponse,
    IntakeResponse,
    PatchResponse,
    ToolCallRecord,
)
from app.schemas.buildings import BuildingId
from app.services.agent_audit import AgentAuditStore
from app.services.agent_specialists import build_plan, detect_chat_intent, section_for_resource_kind
from app.services.agent_tools import AgentToolRegistry


class PropertyAgentSupervisor:
    def __init__(self, output_dir: Path) -> None:
        self._tools = AgentToolRegistry(output_dir)
        self._audit = AgentAuditStore(output_dir)

    def tool_names(self) -> list[str]:
        return self._tools.names()

    async def chat(self, building_id: BuildingId, question: str) -> ChatResponse:
        intent = detect_chat_intent(question)
        plan = build_plan(
            building_id=building_id,
            intent=intent,
            mode="read_only",
            objective=question,
            tools=["search_context"],
        )
        search = await self._tools.call("search_context", building_id=building_id, query=question)
        answer = synthesize_answer(question, search)
        response = ChatResponse(
            answer=answer,
            plan=plan,
            tool_calls=[search],
            evidence_titles=[item["title"] for item in search.output.get("evidence", [])],
        )
        await self._audit.append(
            building_id=building_id,
            plan=plan,
            tool_calls=[search],
            result_status="ok" if search.status == "ok" else search.status,
            result_summary=answer[:240],
        )
        return response

    async def intake(
        self,
        *,
        building_id: BuildingId,
        resource_name: str,
        resource_kind: str,
        content: str,
        notes: str,
        apply: bool,
    ) -> IntakeResponse:
        target_section = section_for_resource_kind(resource_kind)
        plan = build_plan(
            building_id=building_id,
            intent="resource_intake",
            mode="write" if apply else "dry_run",
            objective=f"Validate and route resource {resource_name!r}.",
            tools=["validate_resource", "dry_run_context_patch"] + (["write_context_patch"] if apply else []),
            target_section=target_section,
        )
        validation = await self._tools.call(
            "validate_resource",
            resource_kind=resource_kind,
            content=content,
        )
        calls = [validation]
        if validation.status != "ok":
            await self._audit.append(
                building_id=building_id,
                plan=plan,
                tool_calls=calls,
                result_status="blocked",
                result_summary=validation.summary,
            )
            return IntakeResponse(
                status="rejected",
                reason=validation.summary,
                plan=plan,
                tool_calls=calls,
            )

        summary = build_resource_summary(resource_name, resource_kind, content, notes)
        patch_tool = "write_context_patch" if apply else "dry_run_context_patch"
        patch = await self._tools.call(
            patch_tool,
            building_id=building_id,
            target_section=target_section,
            content=summary,
            reason=f"resource intake: {resource_name}",
        )
        calls.append(patch)
        result_status = "written" if apply and patch.status == "ok" else "dry_run"
        if patch.status != "ok":
            result_status = "rejected"
        await self._audit.append(
            building_id=building_id,
            plan=plan,
            tool_calls=calls,
            result_status="ok" if patch.status == "ok" else patch.status,
            result_summary=patch.summary,
        )
        return IntakeResponse(
            status=result_status,  # type: ignore[arg-type]
            reason=patch.summary,
            plan=plan,
            tool_calls=calls,
            patch_preview=patch.output.get("patch_preview"),
        )

    async def patch(
        self,
        *,
        building_id: BuildingId,
        target_section: str,
        content: str,
        reason: str,
        apply: bool,
    ) -> PatchResponse:
        plan = build_plan(
            building_id=building_id,
            intent="context_writer",
            mode="write" if apply else "dry_run",
            objective=reason,
            tools=["dry_run_context_patch"] + (["write_context_patch"] if apply else []),
            target_section=target_section,
        )
        tool = "write_context_patch" if apply else "dry_run_context_patch"
        patch = await self._tools.call(
            tool,
            building_id=building_id,
            target_section=target_section,
            content=content,
            reason=reason,
        )
        status = "written" if apply and patch.status == "ok" else "dry_run"
        if patch.status != "ok":
            status = "blocked"
        await self._audit.append(
            building_id=building_id,
            plan=plan,
            tool_calls=[patch],
            result_status="ok" if patch.status == "ok" else patch.status,
            result_summary=patch.summary,
        )
        return PatchResponse(
            status=status,  # type: ignore[arg-type]
            reason=patch.summary,
            plan=plan,
            tool_calls=[patch],
            patch_preview=str(patch.output.get("patch_preview", "")),
        )

    async def audit(self, building_id: BuildingId) -> AuditLogResponse:
        return AuditLogResponse(building_id=building_id, events=await self._audit.list(building_id))


def synthesize_answer(question: str, search: ToolCallRecord) -> str:
    if search.status != "ok":
        return search.summary
    evidence = search.output.get("evidence", [])
    if not evidence:
        return "I could not find enough evidence in the building context to answer that."
    first = evidence[0]
    body_lines = [line.strip(" |-") for line in str(first["body"]).splitlines() if line.strip()]
    bullets = "\n".join(f"- {line}" for line in body_lines[:6])
    return f"From `{first['title']}`, the strongest context I found for “{question}” is:\n\n{bullets}"


def build_resource_summary(resource_name: str, resource_kind: str, content: str, notes: str) -> str:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    selected = "\n".join(f"- {line[:220]}" for line in lines[:6])
    if not selected:
        selected = "- No readable text after validation."
    note = f"\n- Intake note: {notes}" if notes.strip() else ""
    return f"- Resource: {resource_name}\n- Kind: {resource_kind}{note}\n\nAccepted evidence:\n{selected}"


def get_property_agent_supervisor(output_dir: Path) -> PropertyAgentSupervisor:
    return PropertyAgentSupervisor(output_dir=output_dir)
