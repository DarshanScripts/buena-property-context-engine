from __future__ import annotations

from app.schemas.agents import AgentActionPlan, AgentIntent, AgentMode
from app.schemas.buildings import BuildingId


SPECIALIST_BY_INTENT: dict[AgentIntent, str] = {
    "financial_anomaly": "financial_anomaly_agent",
    "owner_lookup": "owner_lookup_agent",
    "maintenance_topic": "maintenance_topic_agent",
    "service_provider": "service_provider_agent",
    "context_writer": "context_writer_agent",
    "resource_intake": "resource_intake_agent",
    "general_context": "general_context_agent",
}

TARGET_SECTION_BY_KIND = {
    "email": "communications",
    "letter": "meetings_and_decisions",
    "invoice": "financials",
    "bank": "financials",
    "text": "open_topics",
    "other": "open_topics",
}


def detect_chat_intent(question: str) -> AgentIntent:
    lowered = question.lower()
    if any(term in lowered for term in ("risk", "anomal", "unpaid", "payment", "invoice", "financial")):
        return "financial_anomaly"
    if any(term in lowered for term in ("owner", "owns", "unit", "we ", "eh-", "eig")):
        return "owner_lookup"
    if any(term in lowered for term in ("maintenance", "repair", "heating", "water", "damage", "topic", "open")):
        return "maintenance_topic"
    if any(term in lowered for term in ("provider", "vendor", "contractor", "service", "dienstleister")):
        return "service_provider"
    return "general_context"


def section_for_resource_kind(kind: str) -> str:
    return TARGET_SECTION_BY_KIND.get(kind.strip().lower(), "open_topics")


def build_plan(
    *,
    building_id: BuildingId,
    intent: AgentIntent,
    mode: AgentMode,
    objective: str,
    tools: list[str],
    target_section: str | None = None,
    confidence: float = 0.74,
) -> AgentActionPlan:
    return AgentActionPlan(
        agent=SPECIALIST_BY_INTENT[intent],
        intent=intent,
        mode=mode,
        building_id=building_id,
        objective=objective,
        tools=tools,
        target_section=target_section,
        confidence=confidence,
        safety_checks=[
            "only registered tools may run",
            "building id is path constrained",
            "protected <user> blocks are immutable",
            "write tools require dry-run patch preview first",
            "all actions append audit events",
        ],
        rollback="Restore the previous markdown from patch_preview diff or source control.",
    )
