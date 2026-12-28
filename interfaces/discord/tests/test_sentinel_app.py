"""Behavioral tests for SentinelApp across chat, vault, music, PF2e, and notifications."""

from __future__ import annotations

import pytest

from action_token import ActionToken
from core_port import CoreHttpError, CoreTimeoutError, InMemoryCoreAdapter
from sentinel_app import AccessPolicy, SentinelApp
from surface_model import (
    ActionRowBlock,
    ActorContext,
    Card,
    Deferred,
    FilePayload,
    OpenForm,
    SurfaceCapabilities,
    TextSection,
    UploadedFile,
)

SECRET = b"unit-test-secret"


def _ctx(*, user_id: str = "42", has_mc: bool = True, can_thread: bool = True, user_install: bool = False) -> ActorContext:
    return ActorContext(
        user_id=user_id,
        display_name="GM",
        conversation_id="ch-1",
        surface=SurfaceCapabilities(
            can_create_thread=can_thread,
            has_message_content=has_mc,
            is_dm=False,
            is_user_install=user_install,
        ),
    )


@pytest.mark.asyncio
async def test_sen_chat_attaches_reply_button_when_zero_intent_or_private():
    core = InMemoryCoreAdapter(chat_reply="Here is my answer.")
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"42"})))

    # With MESSAGE_CONTENT enabled in a guild thread-capable channel -> opens thread, no Reply button needed
    d1 = app.invoke(_ctx(has_mc=True, can_thread=True), "sen.chat", {"prompt": "Hello world"})
    assert isinstance(d1, Deferred)
    assert d1.open_thread_title == "Hello world"
    card1 = await d1.work()
    assert isinstance(card1, Card)
    assert not any(isinstance(b, ActionRowBlock) for b in card1.blocks)

    # With MESSAGE_CONTENT disabled -> zero-intent Reply button attached, no thread
    d2 = app.invoke(_ctx(has_mc=False, can_thread=True), "sen.chat", {"prompt": "Hello world"})
    assert isinstance(d2, Deferred)
    card2 = await d2.work()
    assert isinstance(card2, Card)
    assert any(isinstance(b, ActionRowBlock) and b.buttons[0].label == "Reply" for b in card2.blocks)

    # Clicking Reply opens modal synchronously
    token = [b for b in card2.blocks if isinstance(b, ActionRowBlock)][0].buttons[0].token.encode(SECRET)
    form_resp = app.invoke_token(_ctx(has_mc=False), token)
    assert isinstance(form_resp, OpenForm)
    assert form_resp.form.fields[0].name == "prompt"


@pytest.mark.asyncio
async def test_actor_mismatch_and_admin_gate_fail_closed():
    core = InMemoryCoreAdapter()
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(admin_ids=frozenset()))

    # Empty admin_ids denies all admin commands
    denied = app.invoke(_ctx(user_id="42"), "vault.ops_sweep", {"dry_run": True})
    assert isinstance(denied, Card)
    assert denied.accent == "danger"
    assert denied.ephemeral is True

    # Actor-bound token cannot be clicked by a different user
    raw_tok = ActionToken("vault.inbox_refresh", actor_id="42").encode(SECRET)
    wrong_user = app.invoke_token(_ctx(user_id="99"), raw_tok)
    assert isinstance(wrong_user, Card)
    assert wrong_user.accent == "danger"
    assert "Not Your Action" in (wrong_user.title or "")


@pytest.mark.asyncio
async def test_vault_inbox_in_place_triage_and_two_step_onboarding():
    core = InMemoryCoreAdapter(
        routes={
            ("GET", "inbox"): {
                "entries": [
                    {"entry_n": 1, "proposed_topic": "learning", "candidate_text": "Try Components V2"}
                ]
            },
            ("POST", "inbox/classify"): {"path": "notes/learning/cv2.md"},
            ("GET", "self/profile/status"): {
                "complete": False,
                "paths": {},
                "unfilled": ["self/identity.md", "self/goals.md"],
            },
            ("POST", "self/profile"): {"written": True, "path": "self/identity.md"},
        }
    )
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"42"})))

    # 1. Inbox classify updates existing card in-place
    classify_tok = ActionToken("vault.inbox_classify", {"n": "1"}, actor_id="42").encode(SECRET)
    d = app.invoke_token(_ctx(), classify_tok, submission={"values": ["learning"]})
    assert isinstance(d, Deferred)
    card = await d.work()
    assert isinstance(card, Card)
    assert card.update_existing is True

    # 2. Onboarding step 1: status card with Fill Remaining button
    d_onb = app.invoke(_ctx(), "vault.onboard", {})
    assert isinstance(d_onb, Deferred)
    onb_card = await d_onb.work()
    assert isinstance(onb_card, Card)
    btn_tok = [b for b in onb_card.blocks if isinstance(b, ActionRowBlock)][0].buttons[0].token.encode(SECRET)

    # 3. Onboarding step 2: clicking button opens Modals V2 synchronously with only unfilled fields
    form_resp = app.invoke_token(_ctx(), btn_tok)
    assert isinstance(form_resp, OpenForm)
    assert [f.name for f in form_resp.form.fields] == ["i", "g"]

    # 4. Submitting modal posts to POST /self/profile
    sub_tok = form_resp.form.action.encode(SECRET)
    d_sub = app.invoke_token(_ctx(), sub_tok, submission={"i": "Ada", "g": "Ship v1"})
    assert isinstance(d_sub, Deferred)
    done = await d_sub.work()
    assert isinstance(done, Card)
    assert done.accent == "success"
    posted_paths = [p["path"] for m, r, p in core.calls if (m, r) == ("POST", "self/profile")]
    assert posted_paths == ["self/identity.md", "self/goals.md"]


@pytest.mark.asyncio
async def test_music_dual_mode_modal_and_inline_dispatch():
    core = InMemoryCoreAdapter(routes={("POST", "modules/music/practice/log"): {"path": "music/2026-12-26.md"}})
    app = SentinelApp(core, signing_secret=SECRET)

    # Bare /music practice opens Modals V2 (5 fields)
    modal_resp = app.invoke(_ctx(), "music.practice", {})
    assert isinstance(modal_resp, OpenForm)
    assert len(modal_resp.form.fields) == 5

    # Inline /music practice executes directly via Deferred
    d = app.invoke(_ctx(), "music.practice", {"instrument": "guitar", "minutes": 45, "pieces": "Bach@110/128", "energy": 4})
    assert isinstance(d, Deferred)
    card = await d.work()
    assert isinstance(card, Card)
    assert card.accent == "success"
    assert any(r == "modules/music/practice/log" for _m, r, _p in core.calls)


@pytest.mark.asyncio
async def test_pathfinder_session_recap_single_line_log_and_npc_fileupload():
    core = InMemoryCoreAdapter(
        routes={
            ("POST", "modules/pathfinder/session"): lambda p: (
                {"date": "2026-12-26", "path": "sessions/2026-12-26.md", "recap_available": True}
                if p.get("verb") == "start"
                else {"line": p.get("args", "")}
            ),
            ("POST", "modules/pathfinder/npc/say"): {"replies": [{"npc": "Varek", "reply": "Watch the door."}]},
            ("POST", "modules/pathfinder/npc/import"): {"name": "Goblin Boss"},
        }
    )
    app = SentinelApp(core, signing_secret=SECRET)

    # Session start produces stateless Recap button
    d_start = app.invoke(_ctx(), "pf.session_start", {})
    assert isinstance(d_start, Deferred)
    start_card = await d_start.work()
    assert isinstance(start_card, Card)
    assert any(isinstance(b, ActionRowBlock) and b.buttons[0].label == "Recap last session" for b in start_card.blocks)

    # Session log normalizes multiline text to single line <= 500 chars
    d_log = app.invoke(_ctx(), "pf.session_log", {"event": "line 1\nline 2"})
    assert isinstance(d_log, Deferred)
    await d_log.work()
    logged = [p for _m, r, p in core.calls if r == "modules/pathfinder/session" and p.get("verb") == "log"][0]
    assert "\n" not in logged["args"]

    # NPC import opens Modals V2 FileUpload when no file is attached, and accepts UploadedFile on submit
    imp_form = app.invoke(_ctx(), "pf.npc_import", {})
    assert isinstance(imp_form, OpenForm)
    assert imp_form.form.fields[0].kind == "file_upload"

    d_imp = app.invoke_token(
        _ctx(),
        imp_form.form.action.encode(SECRET),
        files=(UploadedFile("actor.json", "application/json", b'{"name":"Goblin Boss"}'),),
    )
    assert isinstance(d_imp, Deferred)
    imp_card = await d_imp.work()
    assert isinstance(imp_card, Card)
    assert "Goblin Boss" in str(imp_card.blocks[0])


@pytest.mark.asyncio
async def test_core_error_mapping_and_foundry_notification():
    core = InMemoryCoreAdapter(routes={("GET", "vault/stats"): CoreTimeoutError("slow")})
    app = SentinelApp(core, signing_secret=SECRET)

    d = app.invoke(_ctx(), "vault.stats", {})
    assert isinstance(d, Deferred)
    err_card = await d.work()
    assert isinstance(err_card, Card)
    assert err_card.accent == "warning"
    assert err_card.ephemeral is True

    # Foundry roll notification -> Card
    roll_card = app.render_notification(
        {
            "event_type": "roll",
            "outcome": "criticalSuccess",
            "actor_name": "Seraphina",
            "target_name": "Goblin",
            "narrative": "Direct hit!",
            "roll_total": 28,
            "dc": 14,
            "dc_hidden": False,
        }
    )
    assert roll_card is not None
    assert roll_card.accent == "gold"
    assert "Critical Hit!" in (roll_card.title or "")

    # 409 error maps cleanly
    core_409 = InMemoryCoreAdapter(routes={("POST", "note/classify"): CoreHttpError(409, "conflict")})
    app_409 = SentinelApp(core_409, signing_secret=SECRET)
    d2 = app_409.invoke(_ctx(), "vault.note", {"content": "hello"})
    assert isinstance(d2, Deferred)
    c2 = await d2.work()
    assert isinstance(c2, Card)
    assert "409" in (c2.title or "")


@pytest.mark.asyncio
async def test_pf_stats_formats_player_and_bards_tally():
    core = InMemoryCoreAdapter(
        routes={
            ("POST", "modules/pathfinder/foundry/stats"): {
                "status": "ok",
                "ruleset_id": "pf2e",
                "player": {
                    "display_name": "Valeros",
                    "d20_count": 42,
                    "nat20": 4,
                    "nat1": 2,
                    "avg_d20": 11.5,
                    "outcomes": {"criticalSuccess": 6, "success": 20, "failure": 12, "criticalFailure": 4},
                    "damage_rolled": 180,
                    "max_damage_rolled": 24,
                    "damage_taken": 90,
                    "healing_received": 45,
                    "xp_earned": 1000,
                    "dying_count": 1,
                    "dying_recovery_checks": 1,
                    "top_items": [{"slug": "longsword", "count": 18}],
                },
                "narrative": "Valeros swung true.",
                "narrative_error": None,
            }
        }
    )
    app = SentinelApp(core, signing_secret=SECRET)

    d = app.invoke(_ctx(), "pf.stats", {"player": "Valeros", "bard": True})
    assert isinstance(d, Deferred)
    card = await d.work()
    assert isinstance(card, Card)
    assert card.title == "Bard's Tally"
    body = str(card.blocks[0])
    assert "Stats for Valeros" in body
    assert "Valeros swung true." in body


@pytest.mark.asyncio
async def test_deferred_catches_unexpected_exception():
    app = SentinelApp(InMemoryCoreAdapter(), signing_secret=SECRET)

    async def _boom():
        raise RuntimeError("boom")

    d = app._deferred(_boom)
    assert isinstance(d, Deferred)
    card = await d.work()
    assert isinstance(card, Card)
    assert card.title == "Command Error"
    assert card.accent == "danger"
    assert card.ephemeral is True
    assert "RuntimeError" in str(card.blocks[0])
