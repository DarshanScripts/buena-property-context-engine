# Agentic Property Context Schema

## Goal

The property context system is controlled by agents, but agents are bounded by explicit schemas, registered tools, dry-run previews, immutable human edits, and audit logs.

## Agents

- `general_context_agent`: answers broad questions from context.
- `owner_lookup_agent`: answers owner, unit, and ownership questions.
- `financial_anomaly_agent`: answers invoice, payment, bank, and risk questions.
- `maintenance_topic_agent`: answers repair, damage, heating, water, and open-topic questions.
- `service_provider_agent`: answers vendor, contractor, and service-provider questions.
- `resource_intake_agent`: validates staged resources and routes them to a context section.
- `context_writer_agent`: creates dry-run patches and applies approved context updates.

## Registered Tools

- `read_context`: read one building markdown file.
- `search_context`: retrieve relevant context sections.
- `validate_resource`: reject spam/noise and accept property-management resources.
- `dry_run_context_patch`: produce a diff without writing files.
- `write_context_patch`: write only after dry-run guard checks pass.

## Write Rules

1. A write-capable agent must generate an `AgentActionPlan`.
2. The agent must run `dry_run_context_patch` before writing.
3. The patch must preserve every `<user>...</user>` block byte-for-byte.
4. The agent may only edit the requested building context file.
5. The agent must append an audit event for every accepted, rejected, blocked, or written action.
