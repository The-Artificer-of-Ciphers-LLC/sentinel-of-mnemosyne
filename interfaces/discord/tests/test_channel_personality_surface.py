"""Tests for channel-scoped personalities, SurfaceRouter isolation, /channel, and Webhook delivery."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import httpx
import pytest

import discord_commands
import discord_renderer
from core_port import (
    ChannelBindingView,
    HttpCoreAdapter,
    InMemoryCoreAdapter,
    PersonaChatResult,
)
from reply_delivery import DiscordWebhookDeliveryAdapter, FakeReplyDeliveryAdapter
from sentinel_app import AccessPolicy, SentinelApp
from surface_model import ActorContext, Card, Deferred, OpenForm, SurfaceCapabilities, TextSection

SECRET = b"channel-personality-test-secret"


def _guild_ctx(
    *,
    user_id: str = "42",
    channel_id: str = "ch-1",
    workspace_id: str | None = "guild-1",
    thread_id: str | None = None,
    has_mc: bool = False,
) -> ActorContext:
    return ActorContext(
        user_id=user_id,
        display_name="Tester",
        conversation_id=thread_id or channel_id,
        workspace_id=workspace_id,
        channel_id=channel_id,
        thread_id=thread_id,
        surface=SurfaceCapabilities(
            can_create_thread=False,
            has_message_content=has_mc,
            is_dm=(workspace_id is None),
            is_user_install=False,
        ),
    )


@pytest.mark.asyncio
async def test_surface_router_blocks_vault_outside_second_brain_with_hint():
    core = InMemoryCoreAdapter(
        bindings=[
            ChannelBindingView(
                source="discord",
                channel_id="ch-brain",
                workspace_id="guild-1",
                thread_id=None,
                domain_id="second_brain",
                persona_id="sentinel-default",
                display_name="Sentinel",
                is_bound=True,
                owner_only=True,
            ),
            ChannelBindingView(
                source="discord",
                channel_id="ch-pf",
                workspace_id="guild-1",
                thread_id=None,
                domain_id="pathfinder",
                persona_id="amiri-chronicler",
                display_name="Amiri, Chronicler",
                is_bound=True,
            ),
        ]
    )
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"42"})))

    # vault.stats in #pathfinder -> ephemeral redirect Card naming <#ch-brain>
    resp = await app.invoke_async(_guild_ctx(channel_id="ch-pf"), "vault.stats", {})
    assert isinstance(resp, Card)
    assert resp.ephemeral is True
    assert resp.accent == "warning"
    assert "<#ch-brain>" in resp.blocks[0].markdown

    # vault.note_open (normally synchronous OpenForm) in unbound general guild channel -> blocked Card
    resp_gen = await app.invoke_async(_guild_ctx(channel_id="ch-general"), "vault.note_open", {})
    assert isinstance(resp_gen, Card)
    assert resp_gen.ephemeral is True
    assert "second_brain" in resp_gen.blocks[0].markdown

    # vault.stats in #second-brain -> allowed (Deferred)
    resp_ok = await app.invoke_async(_guild_ctx(channel_id="ch-brain"), "vault.stats", {})
    assert isinstance(resp_ok, Deferred)

    # vault.stats in DM (workspace_id=None) -> allowed (Deferred)
    resp_dm = await app.invoke_async(_guild_ctx(channel_id="dm-42", workspace_id=None), "vault.stats", {})
    assert isinstance(resp_dm, Deferred)


@pytest.mark.asyncio
async def test_surface_router_pf_and_music_isolation_and_unbound_general_rules():
    core = InMemoryCoreAdapter(
        bindings=[
            ChannelBindingView(
                source="discord",
                channel_id="ch-brain",
                workspace_id="guild-1",
                thread_id=None,
                domain_id="second_brain",
                persona_id="sentinel-default",
                display_name="Sentinel",
                is_bound=True,
                owner_only=True,
            ),
            ChannelBindingView(
                source="discord",
                channel_id="ch-pf",
                workspace_id="guild-1",
                thread_id=None,
                domain_id="pathfinder",
                persona_id="amiri-chronicler",
                display_name="Amiri",
                is_bound=True,
            ),
        ]
    )
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"42"})))

    # pf.* blocked in #second-brain
    pf_in_brain = await app.invoke_async(_guild_ctx(channel_id="ch-brain"), "pf.harvest", {"monsters": "goblin"})
    assert isinstance(pf_in_brain, Card)
    assert pf_in_brain.ephemeral is True
    assert "<#ch-pf>" in pf_in_brain.blocks[0].markdown

    # pf.* in unbound #general when #pf IS bound -> redirects to <#ch-pf>
    pf_in_general = await app.invoke_async(_guild_ctx(channel_id="ch-general"), "pf.harvest", {"monsters": "goblin"})
    assert isinstance(pf_in_general, Card)
    assert "<#ch-pf>" in pf_in_general.blocks[0].markdown

    # music.* in unbound #general when NO music channel is bound yet -> allowed
    music_in_general = await app.invoke_async(_guild_ctx(channel_id="ch-general"), "music.stats", {})
    assert isinstance(music_in_general, Deferred)

    # music.* blocked in #pathfinder
    music_in_pf = await app.invoke_async(_guild_ctx(channel_id="ch-pf"), "music.stats", {})
    assert isinstance(music_in_pf, Card)
    assert music_in_pf.ephemeral is True

    # pf.* allowed in #pathfinder
    pf_ok = await app.invoke_async(_guild_ctx(channel_id="ch-pf"), "pf.harvest", {"monsters": "goblin"})
    assert isinstance(pf_ok, Deferred)


@pytest.mark.asyncio
async def test_sen_chat_and_modals_propagate_channel_context_and_persona():
    core = InMemoryCoreAdapter(
        chat_reply="For Golarion!",
        bindings=[
            ChannelBindingView(
                source="discord",
                channel_id="ch-pf",
                workspace_id="guild-1",
                thread_id=None,
                domain_id="pathfinder",
                persona_id="amiri-chronicler",
                display_name="Amiri, Chronicler",
                avatar_url="https://example.test/amiri.png",
                is_bound=True,
            )
        ],
    )
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"42"})))
    ctx = _guild_ctx(channel_id="ch-pf", workspace_id="guild-1", thread_id="th-99")

    for action, params in (
        ("sen.chat", {"prompt": "Who goes there?"}),
        ("sen.reply_submit", {"prompt": "Follow up"}),
        ("sen.context_ask_submit", {"question": "Explain this", "context": "Roll initiative"}),
    ):
        resp = await app.invoke_async(ctx, action, params)
        assert isinstance(resp, Deferred)
        card = await resp.work()
        assert isinstance(card, Card)
        assert card.persona_name == "Amiri, Chronicler"
        assert card.persona_avatar_url == "https://example.test/amiri.png"

    chat_calls = [c for c in core.calls if c[0] == "CHAT"]
    assert len(chat_calls) == 3
    for _method, _path, payload in chat_calls:
        assert payload["source"] == "discord"
        assert payload["channel_id"] == "ch-pf"
        assert payload["workspace_id"] == "guild-1"
        assert payload["thread_id"] == "th-99"


@pytest.mark.asyncio
async def test_channel_admin_modals_v2_and_fail_closed_gate():
    core = InMemoryCoreAdapter()
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"admin-1"})))

    # Non-admin denied on bind_open, bind_submit, unbind, list
    for action in ("channel.bind_open", "channel.bind_submit", "channel.unbind", "channel.list"):
        denied = app.invoke(_guild_ctx(user_id="user-2", channel_id="ch-1"), action, {})
        assert isinstance(denied, Card)
        assert denied.accent == "danger"
        assert denied.ephemeral is True

    # Admin gets synchronous Modals V2 FormSpec with <= 5 fields
    admin_ctx = _guild_ctx(user_id="admin-1", channel_id="ch-music")
    form_resp = app.invoke(admin_ctx, "channel.bind_open", {})
    assert isinstance(form_resp, OpenForm)
    assert 1 <= len(form_resp.form.fields) <= 5

    # Submit modal -> binds channel
    tok = form_resp.form.action.encode(SECRET)
    submit_resp = app.invoke_token(
        admin_ctx,
        tok,
        {"domain_id": "music", "persona_id": "luthier", "display_name": "Luthier", "warmth": "high", "formality": "casual"},
    )
    assert isinstance(submit_resp, Deferred)
    bound_card = await submit_resp.work()
    assert isinstance(bound_card, Card)
    assert bound_card.accent == "success"

    # Status shows bound channel
    status_resp = app.invoke(admin_ctx, "channel.status", {})
    assert isinstance(status_resp, Deferred)
    status_card = await status_resp.work()
    assert "music" in str(status_card.blocks[0])

    # Unbind removes binding
    unbind_resp = app.invoke(admin_ctx, "channel.unbind", {})
    assert isinstance(unbind_resp, Deferred)
    unbind_card = await unbind_resp.work()
    assert unbind_card.title == "Channel Unbound"


@pytest.mark.asyncio
async def test_http_core_adapter_channel_and_persona_contract():
    seen: list[tuple[str, str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else {}
        seen.append((request.method, str(request.url), body))
        if request.url.path == "/message":
            return httpx.Response(
                200,
                json={
                    "content": "Hail!",
                    "model": "qwen",
                    "domain_id": "pathfinder",
                    "persona_id": "amiri-chronicler",
                    "display_name": "Amiri",
                    "avatar_url": "https://example.test/a.png",
                },
            )
        if request.url.path == "/channels/resolve":
            return httpx.Response(
                200,
                json={
                    "source": "discord",
                    "channel_id": "ch-1",
                    "workspace_id": "g-1",
                    "thread_id": None,
                    "domain_id": "pathfinder",
                    "persona_id": "amiri-chronicler",
                    "display_name": "Amiri",
                    "is_bound": True,
                },
            )
        if request.url.path == "/channels/bind":
            return httpx.Response(200, json={**body, "is_bound": True})
        if request.url.path == "/channels/unbind":
            return httpx.Response(200, json={"unbound": True})
        if request.url.path == "/channels":
            return httpx.Response(200, json={"bindings": [{"channel_id": "ch-1", "domain_id": "pathfinder", "persona_id": "amiri", "display_name": "Amiri"}]})
        if request.url.path == "/personas":
            return httpx.Response(200, json={"personas": [{"persona_id": "amiri", "domain_id": "pathfinder"}]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpCoreAdapter(base_url="http://core:8000", api_key="k", client=client)
        res = await adapter.chat_with_persona(
            user_id="42",
            content="hi",
            source="discord",
            channel_id="ch-1",
            workspace_id="g-1",
            thread_id="th-2",
        )
        assert isinstance(res, PersonaChatResult)
        assert res.display_name == "Amiri"
        assert res.domain_id == "pathfinder"

        resolved = await adapter.resolve_binding(channel_id="ch-1", workspace_id="g-1")
        assert resolved.domain_id == "pathfinder"
        assert resolved.is_bound is True

        bound = await adapter.bind_channel(channel_id="ch-1", workspace_id="g-1", domain_id="pathfinder", persona_id="amiri", display_name="Amiri")
        assert bound.is_bound is True
        assert await adapter.unbind_channel(channel_id="ch-1", workspace_id="g-1") is True
        assert len(await adapter.list_bindings(workspace_id="g-1")) == 1
        assert len(await adapter.list_personas(domain_id="pathfinder")) == 1


@pytest.mark.asyncio
async def test_webhook_delivery_adapter_uses_webhook_and_falls_back_gracefully():
    adapter = DiscordWebhookDeliveryAdapter()
    webhook = SimpleNamespace(name="Sentinel Persona Relay", send=AsyncMock())
    channel = SimpleNamespace(
        id=101,
        guild=SimpleNamespace(id=1),
        webhooks=AsyncMock(return_value=[]),
        create_webhook=AsyncMock(return_value=webhook),
        send=AsyncMock(),
    )

    await adapter.send_card(channel, "view-1", [], persona_name="Amiri", persona_avatar_url="https://img/a.png")
    webhook.send.assert_awaited_once_with(
        view="view-1",
        files=[],
        username="Amiri",
        avatar_url="https://img/a.png",
    )
    channel.send.assert_not_awaited()

    # Cached webhook is reused without calling webhooks() again
    await adapter.send_card(channel, "view-2", [], persona_name="Amiri")
    assert channel.create_webhook.await_count == 1
    assert webhook.send.await_count == 2

    # Fallback to channel.send when webhook.send fails
    webhook.send.side_effect = RuntimeError("Forbidden")
    await adapter.send_card(channel, "view-3", [], persona_name="Amiri")
    channel.send.assert_awaited_once_with(view="view-3", files=[])

    # FakeReplyDeliveryAdapter records payloads deterministically
    fake = FakeReplyDeliveryAdapter()
    await fake.send_card(channel, "view-4", persona_name="Luthier")
    assert len(fake.sent) == 1
    assert fake.sent[0]["persona_name"] == "Luthier"


@pytest.mark.asyncio
async def test_discord_renderer_routes_public_persona_card_through_delivery_adapter():
    fake_delivery = FakeReplyDeliveryAdapter()
    resp = SimpleNamespace(
        defer=AsyncMock(),
        send_modal=AsyncMock(),
        send_message=AsyncMock(),
        edit_message=AsyncMock(),
    )
    followup = SimpleNamespace(send=AsyncMock())
    channel = SimpleNamespace(id=55, guild=SimpleNamespace(id=99))
    interaction = SimpleNamespace(
        guild_id=99,
        channel=channel,
        response=resp,
        followup=followup,
        delete_original_response=AsyncMock(),
    )

    async def _work() -> Card:
        return Card(blocks=(TextSection("Hello!"),), persona_name="Amiri", persona_avatar_url="https://img/a.png")

    await discord_renderer.send_surface_response(
        interaction,
        Deferred(work=_work),
        signing_secret=SECRET,
        on_modal_submit=AsyncMock(),
        delivery_adapter=fake_delivery,
    )
    assert len(fake_delivery.sent) == 1
    assert fake_delivery.sent[0]["persona_name"] == "Amiri"
    interaction.delete_original_response.assert_awaited_once()
    followup.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_build_actor_context_thread_and_uniform_guard_channel():
    thread_channel = SimpleNamespace(id=999, parent_id=123, create_thread=None)
    inter = SimpleNamespace(
        guild_id=77,
        channel_id=999,
        channel=thread_channel,
        authorizing_integration_owners=None,
        user=SimpleNamespace(id=42, display_name="User"),
    )
    ctx = discord_commands.build_actor_context(inter, has_message_content=False)
    assert ctx.workspace_id == "77"
    assert ctx.channel_id == "123"
    assert ctx.thread_id == "999"

    # Guard channel blocks /music, /pf, /vault ask, /channel, and context menus when outside allowlist
    tree = discord.app_commands.CommandTree(None)
    dispatched: list[str] = []

    async def _dispatch(_i, action, _p, _f):
        dispatched.append(action)

    registered = discord_commands.register_commands(tree, dispatch=_dispatch, allowed_channel_ids={111})
    assert "channel" in registered

    blocked_inter = SimpleNamespace(
        guild_id=77,
        channel_id=222,
        response=SimpleNamespace(send_message=AsyncMock()),
    )
    music_group = next(c for c in tree.commands if getattr(c, "name", None) == "music")
    stats_cmd = next(c for c in music_group.commands if getattr(c, "name", None) == "stats")
    await stats_cmd.callback(blocked_inter)
    assert dispatched == []
    blocked_inter.response.send_message.assert_awaited_once()

    channel_group = next(c for c in tree.commands if getattr(c, "name", None) == "channel")
    assert {getattr(c, "name", None) for c in channel_group.commands} == {"bind", "status", "unbind", "list"}


@pytest.mark.asyncio
async def test_register_commands_dispatches_allowed_commands_without_recursion():
    for allowlist in (set(), {111}):
        tree = discord.app_commands.CommandTree(None)
        dispatched: list[tuple[str, dict]] = []

        async def _dispatch(_i, action, params, _f):
            dispatched.append((action, dict(params)))

        discord_commands.register_commands(tree, dispatch=_dispatch, allowed_channel_ids=allowlist)

        allowed_inter = SimpleNamespace(
            guild_id=77,
            channel_id=111,
            response=SimpleNamespace(send_message=AsyncMock()),
        )

        channel_group = next(c for c in tree.commands if getattr(c, "name", None) == "channel")
        bind_cmd = next(c for c in channel_group.commands if getattr(c, "name", None) == "bind")
        await bind_cmd.callback(allowed_inter)

        sen_cmd = next(c for c in tree.commands if getattr(c, "name", None) == "sen")
        await sen_cmd.callback(allowed_inter, prompt="hello", private=False)

        music_group = next(c for c in tree.commands if getattr(c, "name", None) == "music")
        stats_cmd = next(c for c in music_group.commands if getattr(c, "name", None) == "stats")
        await stats_cmd.callback(allowed_inter)

        assert dispatched == [
            ("channel.bind_open", {}),
            ("sen.chat", {"prompt": "hello", "private": False}),
            ("music.stats", {}),
        ]
        allowed_inter.response.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_channel_bind_submit_defaults_blank_persona_id_by_domain():
    core = InMemoryCoreAdapter()
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"admin-1"})))
    admin_ctx = _guild_ctx(user_id="admin-1", channel_id="ch-1")

    for domain_id, expected_persona in (("music", "music-coach"), ("pathfinder", "pf-chronicler")):
        form_resp = app.invoke(admin_ctx, "channel.bind_open", {})
        assert isinstance(form_resp, OpenForm)
        tok = form_resp.form.action.encode(SECRET)
        submit_resp = app.invoke_token(
            admin_ctx,
            tok,
            {"domain_id": domain_id, "persona_id": "", "display_name": ""},
        )
        assert isinstance(submit_resp, Deferred)
        card = await submit_resp.work()
        assert card.accent == "success"
        bound = core.bindings[("discord", "ch-1", "guild-1", None)]
        assert bound.persona_id == expected_persona


@pytest.mark.asyncio
async def test_pf_foundry_search_and_summarize_slash_commands_and_cards():
    tree = discord.app_commands.CommandTree(None)
    dispatched: list[tuple[str, dict]] = []

    async def _dispatch(_i, action, params, _f):
        dispatched.append((action, dict(params)))

    discord_commands.register_commands(tree, dispatch=_dispatch, allowed_channel_ids=set())

    pf_group = next(c for c in tree.commands if getattr(c, "name", None) == "pf")
    foundry_group = next(c for c in pf_group.commands if getattr(c, "name", None) == "foundry")
    search_cmd = next(c for c in foundry_group.commands if getattr(c, "name", None) == "search")
    summarize_cmd = next(c for c in foundry_group.commands if getattr(c, "name", None) == "summarize")

    inter = SimpleNamespace(
        guild_id=77,
        channel_id=111,
        response=SimpleNamespace(send_message=AsyncMock()),
    )
    await search_cmd.callback(inter, query="Cannery", date_from=None, date_to=None, limit=5)
    await summarize_cmd.callback(inter, query="Alice", date_from=None, date_to=None, limit=10)

    assert dispatched == [
        ("pf.foundry_search", {"query": "Cannery", "date_from": None, "date_to": None, "limit": 5}),
        ("pf.foundry_summarize", {"query": "Alice", "date_from": None, "date_to": None, "limit": 10}),
    ]

    core = InMemoryCoreAdapter()

    async def _fake_post(route, _payload, **_kw):
        if route == "modules/pathfinder/foundry/search":
            return {
                "total_matches": 1,
                "results": [{"date": "2026-12-27", "match_count": 2, "snippet": "Smuggled goods at the cannery"}],
            }
        return {
            "total_rows": 3,
            "summary_text": "Discussed cannery crates.",
            "speakers": [{"speaker": "Alice Twoorb", "count": 2}],
            "highlights": [{"speaker": "Alice Twoorb", "content": "Check the crates."}],
        }

    core.post = AsyncMock(side_effect=_fake_post)
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"admin-1"})))
    pf_ctx = _guild_ctx(user_id="user-1", channel_id="ch-pf")
    core.bindings[("discord", "ch-pf", "guild-1", None)] = ChannelBindingView(
        source="discord",
        channel_id="ch-pf",
        workspace_id="guild-1",
        thread_id=None,
        domain_id="pathfinder",
        persona_id="pf-chronicler",
        display_name="Amiri, Chronicler",
        is_bound=True,
    )

    s_resp = app.invoke(pf_ctx, "pf.foundry_search", {"query": "Cannery"})
    assert isinstance(s_resp, Deferred)
    s_card = await s_resp.work()
    assert "Cannery" in s_card.title
    assert "Smuggled goods" in s_card.blocks[0].markdown

    sum_resp = app.invoke(pf_ctx, "pf.foundry_summarize", {"query": "Alice"})
    assert isinstance(sum_resp, Deferred)
    sum_card = await sum_resp.work()
    assert "Alice Twoorb" in sum_card.blocks[0].markdown


@pytest.mark.asyncio
async def test_music_discovery_slash_commands_and_cards():
    tree = discord.app_commands.CommandTree(None)
    dispatched: list[tuple[str, dict]] = []

    async def _dispatch(_i, action, params, _f):
        dispatched.append((action, dict(params)))

    discord_commands.register_commands(tree, dispatch=_dispatch, allowed_channel_ids=set())

    music_group = next(c for c in tree.commands if getattr(c, "name", None) == "music")
    inter = SimpleNamespace(
        guild_id=77,
        channel_id=111,
        response=SimpleNamespace(send_message=AsyncMock()),
    )

    by_name = {c.name: c for c in music_group.commands}
    await by_name["listens"].callback(inter, count=5, username=None)
    await by_name["enrich"].callback(inter, note_path="music/ideas/riff.md", count=3, username=None)
    await by_name["discogs"].callback(inter, query="Kind of Blue", release=None, limit=5, username=None)
    await by_name["want"].callback(inter, release_id=123, notes="study", idea="riff", rating=5)
    await by_name["recs"].callback(inter, count=5, limit=5)

    assert [a for a, _ in dispatched] == [
        "music.listens",
        "music.enrich",
        "music.discogs",
        "music.want",
        "music.recs",
    ]

    core = InMemoryCoreAdapter()

    async def _fake_post(route, _payload, **_kw):
        if route == "modules/music/discovery/listenbrainz":
            return {"status": "ok", "listens": [{"artist_name": "The Pretty Reckless", "track_name": "Already Dead"}], "recommendations": []}
        if route == "modules/music/discovery/listenbrainz/enrich":
            return {"status": "ok", "note_path": "music/ideas/riff.md", "listen_count": 3}
        if route == "modules/music/discovery/discogs":
            return {"status": "ok", "results": [{"id": 123, "title": "Kind of Blue", "year": 1959}]}
        if route == "modules/music/discovery/discogs/wantlist":
            return {"added": True, "note_path": "music/ideas/riff.md"}
        return {"status": "ok", "recommendations": [{"artist": "Miles Davis", "title": "Kind of Blue", "release_id": 123}]}

    core.post = AsyncMock(side_effect=_fake_post)
    app = SentinelApp(core, signing_secret=SECRET, policy=AccessPolicy(frozenset({"admin-1"})))
    music_ctx = _guild_ctx(user_id="user-1", channel_id="ch-music")
    core.bindings[("discord", "ch-music", "guild-1", None)] = ChannelBindingView(
        source="discord",
        channel_id="ch-music",
        workspace_id="guild-1",
        thread_id=None,
        domain_id="music",
        persona_id="music-coach",
        display_name="Luthier",
        is_bound=True,
    )

    for action, params, expected in (
        ("music.listens", {"count": 5}, "Already Dead"),
        ("music.enrich", {"note_path": "music/ideas/riff.md", "count": 3}, "3"),
        ("music.discogs", {"query": "Kind of Blue"}, "Kind of Blue"),
        ("music.want", {"release_id": 123, "idea": "riff"}, "123"),
        ("music.recs", {"count": 5, "limit": 5}, "Miles Davis"),
    ):
        resp = app.invoke(music_ctx, action, params)
        assert isinstance(resp, Deferred)
        card = await resp.work()
        assert expected in card.blocks[0].markdown
