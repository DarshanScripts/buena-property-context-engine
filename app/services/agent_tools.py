from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anyio

from app.schemas.agents import ToolCallRecord
from app.schemas.buildings import BuildingId
from app.services.context_guard import (
    sanitize_agent_markdown,
    unified_diff,
    validate_human_authority,
)

ToolHandler = Callable[..., Awaitable[ToolCallRecord]]

PROPERTY_TERMS = {
    "property",
    "building",
    "tenant",
    "owner",
    "invoice",
    "payment",
    "maintenance",
    "meeting",
    "heating",
    "water",
    "repair",
    "vendor",
    "weg",
    "eigentümer",
    "eigentuemer",
    "mieter",
    "rechnung",
    "zahlung",
    "instandhaltung",
    "versammlung",
}

SPAM_TERMS = {
    "buy now",
    "casino",
    "lottery winner",
    "crypto giveaway",
    "viagra",
    "click here to claim",
}


class AgentToolRegistry:
    def __init__(self, output_dir: Path) -> None:
        self._output_dir = output_dir
        self._tools: dict[str, ToolHandler] = {
            "read_context": self.read_context,
            "search_context": self.search_context,
            "validate_resource": self.validate_resource,
            "dry_run_context_patch": self.dry_run_context_patch,
            "write_context_patch": self.write_context_patch,
        }

    def names(self) -> list[str]:
        return sorted(self._tools)

    async def call(self, name: str, **kwargs: Any) -> ToolCallRecord:
        tool = self._tools.get(name)
        if tool is None:
            return ToolCallRecord(tool=name, status="blocked", summary="Tool is not registered.")
        try:
            return await tool(**kwargs)
        except Exception as exc:  # pragma: no cover - defensive boundary
            return ToolCallRecord(tool=name, status="error", summary=str(exc))

    def _path(self, building_id: BuildingId) -> Path:
        return self._output_dir / f"{building_id}.md"

    async def read_context(self, *, building_id: BuildingId) -> ToolCallRecord:
        path = self._path(building_id)
        if not await anyio.Path(path).is_file():
            return ToolCallRecord(
                tool="read_context",
                status="blocked",
                summary=f"Context file not found for {building_id}.",
            )
        text = await anyio.Path(path).read_text(encoding="utf-8")
        return ToolCallRecord(
            tool="read_context",
            status="ok",
            summary=f"Loaded {len(text)} characters.",
            output={"context": text},
        )

    async def search_context(self, *, building_id: BuildingId, query: str) -> ToolCallRecord:
        read = await self.read_context(building_id=building_id)
        if read.status != "ok":
            return ToolCallRecord(tool="search_context", status=read.status, summary=read.summary)
        context = str(read.output["context"])
        terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_-]{3,}", query)}
        sections = split_sections(context)
        scored: list[tuple[int, str, str]] = []
        for title, body in sections:
            haystack = f"{title} {body}".lower()
            score = sum(1 for term in terms if term in haystack)
            score += section_intent_boost(query, title)
            if score:
                scored.append((score, title, trim(body)))
        scored.sort(reverse=True, key=lambda item: item[0])
        evidence = [{"title": title, "body": body} for _, title, body in scored[:5]]
        return ToolCallRecord(
            tool="search_context",
            status="ok",
            summary=f"Retrieved {len(evidence)} evidence sections.",
            output={"evidence": evidence},
        )

    async def validate_resource(self, *, resource_kind: str, content: str) -> ToolCallRecord:
        lowered = content.lower()
        if len(content.strip()) < 20:
            return ToolCallRecord(
                tool="validate_resource",
                status="blocked",
                summary="Rejected because content is too short.",
                output={"valid": False, "confidence": 0.0},
            )
        if any(term in lowered for term in SPAM_TERMS):
            return ToolCallRecord(
                tool="validate_resource",
                status="blocked",
                summary="Rejected because content looks like spam.",
                output={"valid": False, "confidence": 0.05},
            )
        signals = sorted(term for term in PROPERTY_TERMS if term in lowered)
        if not signals:
            return ToolCallRecord(
                tool="validate_resource",
                status="blocked",
                summary="Rejected because no property-management signal was found.",
                output={"valid": False, "confidence": 0.25},
            )
        confidence = min(0.96, 0.58 + (len(signals) * 0.07))
        return ToolCallRecord(
            tool="validate_resource",
            status="ok",
            summary=f"Accepted {resource_kind} with signals: {', '.join(signals[:5])}.",
            output={"valid": True, "confidence": round(confidence, 2), "signals": signals},
        )

    async def dry_run_context_patch(
        self,
        *,
        building_id: BuildingId,
        target_section: str,
        content: str,
        reason: str,
    ) -> ToolCallRecord:
        read = await self.read_context(building_id=building_id)
        if read.status != "ok":
            return ToolCallRecord(tool="dry_run_context_patch", status=read.status, summary=read.summary)
        before = str(read.output["context"])
        after = build_context_update(before, target_section, content, reason, write=False)
        guard = validate_human_authority(before, after)
        diff = unified_diff(before, after, f"{building_id}.md", f"{building_id}.agent.md")
        status = "ok" if guard.ok else "blocked"
        return ToolCallRecord(
            tool="dry_run_context_patch",
            status=status,
            summary=guard.reason,
            output={"patch_preview": diff, "candidate_context": after, "target_section": target_section},
        )

    async def write_context_patch(
        self,
        *,
        building_id: BuildingId,
        target_section: str,
        content: str,
        reason: str,
    ) -> ToolCallRecord:
        dry_run = await self.dry_run_context_patch(
            building_id=building_id,
            target_section=target_section,
            content=content,
            reason=reason,
        )
        if dry_run.status != "ok":
            return ToolCallRecord(
                tool="write_context_patch",
                status=dry_run.status,
                summary=dry_run.summary,
                output=dry_run.output,
            )
        path = self._path(building_id)
        await anyio.Path(path).write_text(str(dry_run.output["candidate_context"]), encoding="utf-8")
        return ToolCallRecord(
            tool="write_context_patch",
            status="ok",
            summary="Context patch written after successful dry-run guard checks.",
            output={"patch_preview": dry_run.output["patch_preview"], "target_section": target_section},
        )


def split_sections(markdown: str) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"^##\s+(?P<title>.+?)\n", markdown, flags=re.MULTILINE))
    if not matches:
        return [("Document", markdown)]
    sections = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        sections.append((match.group("title").strip(), markdown[start:end].strip()))
    return sections


def trim(value: str, max_lines: int = 18) -> str:
    lines = [line.rstrip() for line in value.splitlines() if line.strip()]
    return "\n".join(lines[:max_lines] + (["..."] if len(lines) > max_lines else []))


def section_intent_boost(query: str, title: str) -> int:
    lowered = query.lower()
    title_lower = title.lower()
    boosts = [
        (("owner", "owns", "unit", "we ", "eh-", "eig"), ("owner", "unit"), 6),
        (("invoice", "payment", "unpaid", "financial", "risk", "anomal"), ("financial", "invoice", "payment"), 6),
        (("maintenance", "repair", "heating", "water", "damage", "topic"), ("topic", "maintenance", "repair"), 6),
        (("provider", "vendor", "contractor", "service"), ("provider", "vendor", "contractor", "service"), 6),
    ]
    for query_terms, title_terms, score in boosts:
        if any(term in lowered for term in query_terms) and any(term in title_lower for term in title_terms):
            return score
    return 0


def build_context_update(before: str, target_section: str, content: str, reason: str, write: bool) -> str:
    safe_content = sanitize_agent_markdown(content)
    safe_reason = sanitize_agent_markdown(reason)
    stamp = datetime.now(UTC).isoformat()
    mode = "WRITE" if write else "DRY_RUN"
    block = "\n".join(
        [
            f'<!-- AGENT_CONTEXT_START mode="{mode}" target="{target_section}" created_at="{stamp}" -->',
            f"### Agent update: {safe_reason}",
            "",
            safe_content,
            "<!-- AGENT_CONTEXT_END -->",
        ]
    )
    heading = re.search(rf"^##\s+{re.escape(target_section)}\s*$", before, flags=re.MULTILINE | re.IGNORECASE)
    if heading is None:
        return before.rstrip() + f"\n\n## {target_section}\n\n{block}\n"
    insert_at = heading.end()
    return before[:insert_at] + "\n\n" + block + before[insert_at:]
