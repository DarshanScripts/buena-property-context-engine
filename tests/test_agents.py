from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def write_sample_context(output_dir: Path) -> None:
    (output_dir / "HAUS-12.md").write_text(
        "\n".join(
            [
                "# HAUS-12",
                "",
                "## owners",
                "",
                "| Unit | Owner |",
                "| --- | --- |",
                "| WE 01 | Osman Jacob |",
                "",
                "## financials",
                "",
                "- Invoice RG-100 remains unpaid and needs review.",
                "",
                "## open_topics",
                "",
                "<user id=\"u1\">Human note: never overwrite this roof leak context.</user>",
                "",
            ]
        ),
        encoding="utf-8",
    )


def test_agent_tools_are_registered(client: TestClient) -> None:
    r = client.get("/api/v1/agents/tools")
    assert r.status_code == 200
    assert r.json()["tools"] == [
        "dry_run_context_patch",
        "read_context",
        "search_context",
        "validate_resource",
        "write_context_patch",
    ]


def test_agent_chat_uses_specialist_and_audit(
    client: TestClient,
    output_dir: Path,
) -> None:
    write_sample_context(output_dir)
    r = client.post(
        "/api/v1/agents/chat",
        json={"building_id": "HAUS-12", "question": "Who owns WE 01?"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "Osman Jacob" in body["answer"]
    assert body["plan"]["agent"] == "owner_lookup_agent"
    assert body["tool_calls"][0]["tool"] == "search_context"

    audit = client.get("/api/v1/agents/audit/HAUS-12")
    assert audit.status_code == 200
    assert audit.json()["events"][0]["agent"] == "owner_lookup_agent"


def test_agent_patch_dry_run_does_not_mutate(
    client: TestClient,
    output_dir: Path,
) -> None:
    write_sample_context(output_dir)
    before = (output_dir / "HAUS-12.md").read_text(encoding="utf-8")
    r = client.post(
        "/api/v1/agents/patch",
        json={
            "building_id": "HAUS-12",
            "target_section": "open_topics",
            "content": "The heating contractor should inspect the boiler.",
            "reason": "maintenance update",
            "apply": False,
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "dry_run"
    assert "+### Agent update: maintenance update" in r.json()["patch_preview"]
    assert (output_dir / "HAUS-12.md").read_text(encoding="utf-8") == before


def test_agent_patch_write_preserves_user_blocks(
    client: TestClient,
    output_dir: Path,
) -> None:
    write_sample_context(output_dir)
    r = client.post(
        "/api/v1/agents/patch",
        json={
            "building_id": "HAUS-12",
            "target_section": "open_topics",
            "content": "The heating contractor should inspect the boiler.",
            "reason": "maintenance update",
            "apply": True,
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "written"
    after = (output_dir / "HAUS-12.md").read_text(encoding="utf-8")
    assert "The heating contractor should inspect the boiler." in after
    assert "<user id=\"u1\">Human note: never overwrite this roof leak context.</user>" in after


def test_agent_intake_rejects_spam_without_writing(
    client: TestClient,
    output_dir: Path,
) -> None:
    write_sample_context(output_dir)
    before = (output_dir / "HAUS-12.md").read_text(encoding="utf-8")
    r = client.post(
        "/api/v1/agents/intake",
        json={
            "building_id": "HAUS-12",
            "resource_name": "promo.txt",
            "resource_kind": "email",
            "content": "BUY NOW casino lottery winner click here to claim",
            "apply": True,
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert (output_dir / "HAUS-12.md").read_text(encoding="utf-8") == before


def test_agent_intake_can_write_valid_resource(
    client: TestClient,
    output_dir: Path,
) -> None:
    write_sample_context(output_dir)
    r = client.post(
        "/api/v1/agents/intake",
        json={
            "building_id": "HAUS-12",
            "resource_name": "heating-email.txt",
            "resource_kind": "email",
            "content": "Tenant reported heating repair needed. Vendor visit planned for the property.",
            "notes": "from manager inbox",
            "apply": True,
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "written"
    after = (output_dir / "HAUS-12.md").read_text(encoding="utf-8")
    assert "heating-email.txt" in after
    assert "from manager inbox" in after
