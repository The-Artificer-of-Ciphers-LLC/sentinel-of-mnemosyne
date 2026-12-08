"""Unit tests for path-normalization and containment guards (CodeQL py/path-injection)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.foundry_chat_import import import_nedb_chatlogs_from_inbox
from app.foundry_import_state_ledger import (
    load_foundry_import_state,
    save_imported_keys,
    save_projection_state,
    state_path_for_inbox,
)
from app.pf_archive_import_plan import build_pf_archive_import_plan


def test_archive_plan_rejects_dotdot_traversal(tmp_path: Path):
    archive = tmp_path / "cartosia"
    archive.mkdir()
    traversal = f"{archive}/../cartosia"

    with pytest.raises(ValueError, match="traversal"):
        build_pf_archive_import_plan(
            archive_root=traversal,
            dry_run=True,
            limit=None,
            confirm_large=False,
        )


def test_archive_plan_rejects_outside_allowed_roots(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(ValueError, match="outside allowed directories"):
        build_pf_archive_import_plan(
            archive_root=str(outside),
            dry_run=True,
            limit=None,
            confirm_large=False,
            allowed_roots=(allowed,),
        )

    with pytest.raises(ValueError, match="outside allowed directories"):
        build_pf_archive_import_plan(
            archive_root="/etc",
            dry_run=True,
            limit=None,
            confirm_large=False,
        )


def test_archive_plan_rejects_symlink_escape(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    escape_link = allowed / "escape"
    escape_link.symlink_to(outside)

    with pytest.raises(ValueError, match="outside allowed directories"):
        build_pf_archive_import_plan(
            archive_root=str(escape_link),
            dry_run=True,
            limit=None,
            confirm_large=False,
            allowed_roots=(allowed,),
        )


def test_archive_plan_rejects_empty_and_null_byte():
    for bad in ("", "/tmp/foo\x00bar"):
        with pytest.raises(ValueError, match="non-empty"):
            build_pf_archive_import_plan(
                archive_root=bad,
                dry_run=True,
                limit=None,
                confirm_large=False,
            )


def test_archive_plan_allows_valid_contained_root(tmp_path: Path):
    allowed = tmp_path / "allowed"
    sub = allowed / "campaign"
    sub.mkdir(parents=True)
    (sub / "Note.md").write_text("# Note\n\nBody text.\n", encoding="utf-8")

    plan = build_pf_archive_import_plan(
        archive_root=str(sub),
        dry_run=True,
        limit=None,
        confirm_large=False,
        allowed_roots=(allowed,),
    )
    assert plan.archive_root == sub.resolve()


@pytest.mark.asyncio
async def test_foundry_chat_import_rejects_traversal_and_escape(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    escape_link = allowed / "escape"
    escape_link.symlink_to(outside)
    obsidian = AsyncMock()

    with pytest.raises(ValueError, match="traversal"):
        await import_nedb_chatlogs_from_inbox(
            inbox_dir=f"{allowed}/../outside",
            dry_run=True,
            limit=None,
            obsidian_client=obsidian,
            allowed_roots=(allowed,),
        )

    with pytest.raises(ValueError, match="outside allowed directories"):
        await import_nedb_chatlogs_from_inbox(
            inbox_dir=str(outside),
            dry_run=True,
            limit=None,
            obsidian_client=obsidian,
            allowed_roots=(allowed,),
        )

    with pytest.raises(ValueError, match="outside allowed directories"):
        await import_nedb_chatlogs_from_inbox(
            inbox_dir=str(escape_link),
            dry_run=True,
            limit=None,
            obsidian_client=obsidian,
            allowed_roots=(allowed,),
        )

    with pytest.raises(ValueError, match="outside allowed directories"):
        await import_nedb_chatlogs_from_inbox(
            inbox_dir="/etc",
            dry_run=True,
            limit=None,
            obsidian_client=obsidian,
        )

    with pytest.raises(ValueError, match="non-empty"):
        await import_nedb_chatlogs_from_inbox(
            inbox_dir="/tmp/bad\x00path",
            dry_run=True,
            limit=None,
            obsidian_client=obsidian,
        )


def test_state_ledger_rejects_traversal_and_outside_paths(tmp_path: Path):
    with pytest.raises(ValueError, match="traversal"):
        state_path_for_inbox(tmp_path / ".." / "escape")

    with pytest.raises(ValueError, match="traversal"):
        load_foundry_import_state(tmp_path / ".." / ".foundry_chat_import_state.json")

    with pytest.raises(ValueError, match="outside allowed directories"):
        load_foundry_import_state(Path("/etc/passwd"))

    with pytest.raises(ValueError, match="outside allowed directories"):
        save_imported_keys(Path("/etc"), {"k1"})

    with pytest.raises(ValueError, match="outside allowed directories"):
        save_projection_state(
            Path("/etc/evil.json"),
            imported_keys={"k1"},
            player_keys=set(),
            npc_keys=set(),
        )
