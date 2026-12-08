"""Parity tests for ADR-0006 noun-specific Pathfinder command contracts.

Verifies:
1. Every contract function returns the exact expected PathfinderModuleCall(route, payload),
   including default vs explicit optional fields.
2. Payload keys and required fields match the real Pydantic request models in
   modules/pathfinder/app/routes/*.py via AST inspection (no third-party
   modules/pathfinder dependencies required).
3. None of the six refactored adapters retain inline ``modules/pathfinder/`` route strings.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from pathfinder_foundry_contract import import_messages_call
from pathfinder_harvest_contract import harvest_call
from pathfinder_ingest_contract import ingest_call
from pathfinder_npc_contract import (
    create_call,
    export_foundry_call,
    import_call,
    pdf_call,
    relate_call,
    say_call,
    show_call as npc_show_call,
    stat_call,
    token_call,
    token_image_call,
    update_call,
)
from pathfinder_session_contract import (
    end_call,
    show_call as session_show_call,
    start_call,
)
from pathfinder_types import PathfinderModuleCall

DISCORD_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = DISCORD_DIR.parent.parent
ROUTES_DIR = REPO_ROOT / "modules" / "pathfinder" / "app" / "routes"


def _extract_pydantic_fields(route_file: Path, model_name: str) -> dict[str, bool]:
    """Return {field_name: is_required} for a BaseModel class in a route file."""
    tree = ast.parse(route_file.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == model_name:
            fields: dict[str, bool] = {}
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    # Required if no default value (`stmt.value is None`), unless Field(default=...)
                    has_default = stmt.value is not None
                    fields[stmt.target.id] = not has_default
            return fields
    raise AssertionError(f"Model {model_name} not found in {route_file}")


# ---------------------------------------------------------------------------
# 1. Exact PathfinderModuleCall(route, payload) parity tests
# ---------------------------------------------------------------------------


def test_session_contracts():
    assert start_call() == PathfinderModuleCall(
        route="modules/pathfinder/session",
        payload={
            "verb": "start",
            "args": "",
            "flags": {"force": False, "recap": False, "retry_recap": False},
            "user_id": "",
        },
    )
    assert start_call(
        args="into the crypt",
        force=True,
        recap=True,
        retry_recap=True,
        user_id="u-1",
    ) == PathfinderModuleCall(
        route="modules/pathfinder/session",
        payload={
            "verb": "start",
            "args": "into the crypt",
            "flags": {"force": True, "recap": True, "retry_recap": True},
            "user_id": "u-1",
        },
    )
    assert session_show_call() == PathfinderModuleCall(
        route="modules/pathfinder/session",
        payload={"verb": "show"},
    )
    assert end_call() == PathfinderModuleCall(
        route="modules/pathfinder/session",
        payload={"verb": "end", "args": "", "flags": {"force": False}, "user_id": ""},
    )
    assert end_call(args="camped", force=True, user_id="u-2") == PathfinderModuleCall(
        route="modules/pathfinder/session",
        payload={"verb": "end", "args": "camped", "flags": {"force": True}, "user_id": "u-2"},
    )


def test_npc_basic_contracts():
    assert create_call(name="Valeros", user_id="u-1") == PathfinderModuleCall(
        route="modules/pathfinder/npc/create",
        payload={"name": "Valeros", "description": "", "user_id": "u-1"},
    )
    assert create_call(
        name="Valeros", description="human fighter", user_id="u-1"
    ) == PathfinderModuleCall(
        route="modules/pathfinder/npc/create",
        payload={"name": "Valeros", "description": "human fighter", "user_id": "u-1"},
    )
    assert update_call(
        name="Valeros", correction="level 5", user_id="u-1"
    ) == PathfinderModuleCall(
        route="modules/pathfinder/npc/update",
        payload={"name": "Valeros", "correction": "level 5", "user_id": "u-1"},
    )
    assert npc_show_call(name="Valeros") == PathfinderModuleCall(
        route="modules/pathfinder/npc/show",
        payload={"name": "Valeros", "user_id": ""},
    )
    assert npc_show_call(name="Valeros", user_id="u-1") == PathfinderModuleCall(
        route="modules/pathfinder/npc/show",
        payload={"name": "Valeros", "user_id": "u-1"},
    )
    assert relate_call(
        name="Valeros", relation="trusts", target="Seoni"
    ) == PathfinderModuleCall(
        route="modules/pathfinder/npc/relate",
        payload={"name": "Valeros", "relation": "trusts", "target": "Seoni"},
    )


def test_npc_rich_contracts():
    assert import_call(actors_json="[]", user_id="u-1") == PathfinderModuleCall(
        route="modules/pathfinder/npc/import",
        payload={"actors_json": "[]", "user_id": "u-1"},
    )
    assert export_foundry_call(name="Seoni") == PathfinderModuleCall(
        route="modules/pathfinder/npc/export-foundry",
        payload={"name": "Seoni"},
    )
    assert token_call(name="Seoni") == PathfinderModuleCall(
        route="modules/pathfinder/npc/token",
        payload={"name": "Seoni"},
    )
    assert token_image_call(name="Seoni", image_b64="AAAA") == PathfinderModuleCall(
        route="modules/pathfinder/npc/token-image",
        payload={"name": "Seoni", "image_b64": "AAAA"},
    )
    assert stat_call(name="Seoni") == PathfinderModuleCall(
        route="modules/pathfinder/npc/stat",
        payload={"name": "Seoni"},
    )
    assert pdf_call(name="Seoni") == PathfinderModuleCall(
        route="modules/pathfinder/npc/pdf",
        payload={"name": "Seoni"},
    )
    assert say_call(names=["Seoni"], user_id="u-1") == PathfinderModuleCall(
        route="modules/pathfinder/npc/say",
        payload={"names": ["Seoni"], "party_line": "", "user_id": "u-1", "history": []},
    )
    assert say_call(
        names=["Seoni", "Valeros"],
        party_line="Ready?",
        user_id="u-1",
        history=[{"party_line": "Hi", "replies": []}],
    ) == PathfinderModuleCall(
        route="modules/pathfinder/npc/say",
        payload={
            "names": ["Seoni", "Valeros"],
            "party_line": "Ready?",
            "user_id": "u-1",
            "history": [{"party_line": "Hi", "replies": []}],
        },
    )


def test_harvest_contract():
    assert harvest_call(names=["Boar"]) == PathfinderModuleCall(
        route="modules/pathfinder/harvest",
        payload={"names": ["Boar"], "user_id": ""},
    )
    assert harvest_call(names=["Boar", "Wolf"], user_id="u-3") == PathfinderModuleCall(
        route="modules/pathfinder/harvest",
        payload={"names": ["Boar", "Wolf"], "user_id": "u-3"},
    )


def test_foundry_contract():
    assert import_messages_call(inbox_dir="/vault/inbox") == PathfinderModuleCall(
        route="modules/pathfinder/foundry/messages/import",
        payload={"inbox_dir": "/vault/inbox", "dry_run": True, "limit": None},
    )
    assert import_messages_call(
        inbox_dir="/vault/custom", dry_run=False, limit=25
    ) == PathfinderModuleCall(
        route="modules/pathfinder/foundry/messages/import",
        payload={"inbox_dir": "/vault/custom", "dry_run": False, "limit": 25},
    )


def test_ingest_contract():
    assert ingest_call(archive_root="/data/pf2e") == PathfinderModuleCall(
        route="modules/pathfinder/ingest",
        payload={
            "archive_root": "/data/pf2e",
            "subfolder": "archive/cartosia",
            "dry_run": True,
            "limit": None,
            "force": False,
            "confirm_large": False,
            "user_id": "",
        },
    )
    assert ingest_call(
        archive_root="/data/pf2e",
        subfolder="archive/custom",
        dry_run=False,
        limit=10,
        force=True,
        confirm_large=True,
        user_id="u-9",
    ) == PathfinderModuleCall(
        route="modules/pathfinder/ingest",
        payload={
            "archive_root": "/data/pf2e",
            "subfolder": "archive/custom",
            "dry_run": False,
            "limit": 10,
            "force": True,
            "confirm_large": True,
            "user_id": "u-9",
        },
    )


# ---------------------------------------------------------------------------
# 2. Schema parity against modules/pathfinder/app/routes/*.py Pydantic models
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("route_filename", "model_name", "call"),
    [
        ("session.py", "SessionRequest", start_call(args="a", force=True, user_id="u")),
        ("session.py", "SessionRequest", session_show_call()),
        ("session.py", "SessionRequest", end_call(args="b", force=False, user_id="u")),
        ("npc.py", "NPCCreateRequest", create_call(name="N", description="D", user_id="u")),
        ("npc.py", "NPCUpdateRequest", update_call(name="N", correction="C", user_id="u")),
        ("npc.py", "NPCShowRequest", npc_show_call(name="N", user_id="u")),
        ("npc.py", "NPCRelateRequest", relate_call(name="N", relation="trusts", target="T")),
        ("npc.py", "NPCImportRequest", import_call(actors_json="[]", user_id="u")),
        ("npc.py", "NPCOutputRequest", export_foundry_call(name="N")),
        ("npc.py", "NPCOutputRequest", token_call(name="N")),
        ("npc.py", "NPCTokenImageRequest", token_image_call(name="N", image_b64="abc")),
        ("npc.py", "NPCOutputRequest", stat_call(name="N")),
        ("npc.py", "NPCOutputRequest", pdf_call(name="N")),
        ("npc.py", "NPCSayRequest", say_call(names=["N"], party_line="hi", user_id="u")),
        ("harvest.py", "HarvestRequest", harvest_call(names=["Boar"], user_id="u")),
        ("foundry.py", "FoundryImportRequest", import_messages_call(inbox_dir="/in")),
        ("ingest.py", "IngestRequest", ingest_call(archive_root="/arch", user_id="u")),
    ],
)
def test_payload_matches_pydantic_route_model(
    route_filename: str, model_name: str, call: PathfinderModuleCall
):
    model_fields = _extract_pydantic_fields(ROUTES_DIR / route_filename, model_name)
    payload_keys = set(call.payload.keys())
    valid_keys = set(model_fields.keys())
    required_keys = {k for k, is_req in model_fields.items() if is_req}

    assert payload_keys <= valid_keys, (
        f"{model_name}: unexpected payload keys {payload_keys - valid_keys}"
    )
    assert required_keys <= payload_keys, (
        f"{model_name}: missing required keys {required_keys - payload_keys}"
    )


# ---------------------------------------------------------------------------
# 3. Adapters contain no inline module route strings
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "adapter_name",
    [
        "pathfinder_session_adapter.py",
        "pathfinder_npc_basic_adapter.py",
        "pathfinder_npc_rich_adapter.py",
        "pathfinder_harvest_adapter.py",
        "pathfinder_foundry_adapter.py",
        "pathfinder_ingest_adapter.py",
    ],
)
def test_adapter_has_no_inline_route_strings(adapter_name: str):
    source = (DISCORD_DIR / adapter_name).read_text(encoding="utf-8")
    assert "modules/pathfinder/" not in source
