from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import anyio

from app.schemas.agents import AgentActionPlan, AgentAuditEvent, ToolCallRecord
from app.schemas.buildings import BuildingId


class AgentAuditStore:
    def __init__(self, output_dir: Path) -> None:
        self._root = output_dir / "agent_audit"

    def _path(self, building_id: BuildingId) -> Path:
        return self._root / f"{building_id}.jsonl"

    async def append(
        self,
        *,
        building_id: BuildingId,
        plan: AgentActionPlan,
        tool_calls: list[ToolCallRecord],
        result_status: str,
        result_summary: str,
    ) -> AgentAuditEvent:
        await anyio.Path(self._root).mkdir(parents=True, exist_ok=True)
        event = AgentAuditEvent(
            event_id=f"AUD-{uuid4().hex[:12]}",
            created_at=datetime.now(UTC).isoformat(),
            building_id=building_id,
            agent=plan.agent,
            intent=plan.intent,
            mode=plan.mode,
            objective=plan.objective,
            plan=plan,
            tool_calls=tool_calls,
            result_status=result_status,  # type: ignore[arg-type]
            result_summary=result_summary,
        )
        line = event.model_dump_json() + "\n"
        async with await anyio.open_file(self._path(building_id), "a", encoding="utf-8") as file:
            await file.write(line)
        return event

    async def list(self, building_id: BuildingId) -> list[AgentAuditEvent]:
        path = self._path(building_id)
        if not await anyio.Path(path).is_file():
            return []
        text = await anyio.Path(path).read_text(encoding="utf-8")
        events = []
        for line in text.splitlines():
            if line.strip():
                events.append(AgentAuditEvent.model_validate(json.loads(line)))
        return events
