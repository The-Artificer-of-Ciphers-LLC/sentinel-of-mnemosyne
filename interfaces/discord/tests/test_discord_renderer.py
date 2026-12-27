"""Tests for Components V2 / Modals V2 rendering, budget enforcement, and command registration."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

import discord_commands
import discord_renderer
from action_token import ActionToken
from surface_model import (
    ActionButton,
    ActionRowBlock,
    Card,
    Deferred,
    FormSpec,
    ModalField,
    OpenForm,
    SelectOptionSpec,
    TextSection,
)

SECRET = b"renderer-test-secret"


def test_enforce_card_budget_attaches_markdown_on_overflow():
    huge_text = "x" * 5000
    card = Card(
        title="Long Report",
        blocks=(
            TextSection(huge_text),
            ActionRowBlock(buttons=(ActionButton("Refresh", ActionToken("vault.ops_status", {"job": "sweep"})),)),
        ),
    )
    trimmed, file_payload = discord_renderer.enforce_card_budget(card)
    assert file_payload is not None
    assert file_payload.filename == "sentinel-response.md"
    assert len(file_payload.data) > 4500
    # Preserves action row while keeping rendered text under budget
    assert any(isinstance(b, ActionRowBlock) for b in trimmed.blocks)
    first_section = [b for b in trimmed.blocks if isinstance(b, TextSection)][0]
    assert len(first_section.markdown) < 3600


def test_compile_layout_view_and_modal():
    card = Card(
        title="Inbox",
        accent="info",
        blocks=(
            TextSection(
                "**#1** test",
                accessory=ActionButton("Discard", ActionToken("vault.inbox_discard", {"n": "1"})),
            ),
        ),
        footer="Showing 1 of 1",
    )
    view, files = discord_renderer.compile_layout_view(card, signing_secret=SECRET)
    assert files == []
    assert len(view.children) == 1  # single Container

    form = FormSpec(
        action=ActionToken("pf.player_onboard_submit", actor_id="1"),
        title="Onboard",
        fields=(
            ModalField("character_name", "Character Name", "short_text"),
            ModalField(
                "style_preset",
                "Style",
                "radio",
                options=(SelectOptionSpec("Tactician", "Tactician", default=True),),
            ),
            ModalField("actors_file", "Upload", "file_upload", required=False),
        ),
    )
    modal = discord_renderer.compile_modal(form, signing_secret=SECRET, on_submit_cb=AsyncMock())
    assert len(modal.children) == 3


@pytest.mark.asyncio
async def test_send_surface_response_modal_never_defers_and_deferred_always_defers():
    # 1. OpenForm must call send_modal and MUST NOT call defer
    resp_open = SimpleNamespace(
        defer=AsyncMock(),
        send_modal=AsyncMock(),
        send_message=AsyncMock(),
        edit_message=AsyncMock(),
    )
    inter_open = SimpleNamespace(response=resp_open, followup=SimpleNamespace(send=AsyncMock()), channel=None)
    form = OpenForm(
        FormSpec(
            action=ActionToken("sen.reply_submit"),
            title="Reply",
            fields=(ModalField("prompt", "Prompt", "long_text"),),
        )
    )
    await discord_renderer.send_surface_response(
        inter_open, form, signing_secret=SECRET, on_modal_submit=AsyncMock()
    )
    resp_open.send_modal.assert_awaited_once()
    resp_open.defer.assert_not_awaited()

    # 2. Deferred must call defer() then followup.send()
    resp_def = SimpleNamespace(
        defer=AsyncMock(),
        send_modal=AsyncMock(),
        send_message=AsyncMock(),
        edit_message=AsyncMock(),
    )
    followup_def = SimpleNamespace(send=AsyncMock())
    inter_def = SimpleNamespace(response=resp_def, followup=followup_def, channel=None)

    async def _work():
        return Card(title="Done", blocks=(TextSection("OK"),))

    await discord_renderer.send_surface_response(
        inter_def, Deferred(work=_work), signing_secret=SECRET, on_modal_submit=AsyncMock()
    )
    resp_def.defer.assert_awaited_once()
    followup_def.send.assert_awaited_once()


def test_register_commands_registers_5_slash_roots_and_3_context_menus():
    tree = discord.app_commands.CommandTree(None)
    registered = discord_commands.register_commands(tree, dispatch=AsyncMock())
    assert registered == [
        "sen",
        "vault",
        "music",
        "pf",
        "channel",
        "Capture to Vault",
        "Ask Sentinel",
        "Log to PF2e Session",
    ]
