"""
Sentinel Discord Bot — Phase 3 Interface.

Command: /sen <message>
  1. Defer within 3s (IFACE-03 — shows "Bot is thinking...")
  2. Create public thread named from first 50 chars of message (IFACE-04)
  3. Parse subcommand prefix (:cmd) or call Core POST /message with X-Sentinel-Key (IFACE-06)
  4. Send AI response into thread
  5. Acknowledge interaction with thread mention (ephemeral)

Subcommands (prefix message with :):
  :help       — list available subcommands
  :capture    — capture text to Obsidian inbox
  :onboard    — answer a few short questions to fill in your self/ profile
  :next       — what to work on next based on goals
  :health     — vault health check
  :goals      — show current active goals
  :reminders  — show current time-bound reminders
  :ralph      — batch process inbox queue
  :pipeline   — full 6 Rs pipeline
  :reweave    — backward pass to update older notes
  :check      — validate schema compliance
  :rethink    — review observations and tensions
  :refactor   — suggest vault restructuring
  :tasks      — show task queue
  :stats      — vault metrics
  :graph      — graph analysis
  :learn      — research a topic
  :remember   — capture a methodology observation
  :revisit    — revisit and update a note
  :connect    — find connections for a note
  :review     — verify note quality
  :seed       — drop raw content into inbox/
  :plugin:*   — plugin commands (help, health, architect, setup, tutorial, upgrade, reseed, add-domain, recommend)

Thread replies:
  Any non-bot message in a Sentinel thread triggers another Core call,
  using the same user_id so Obsidian context carries across the conversation.

User identity: str(interaction.user.id) — Discord snowflake as string.
Thread per invocation: each /sentask creates a fresh thread (never reuses).
"""
import asyncio
import logging
import os
import re

import discord
import httpx
from aiohttp import web
from discord import app_commands
from shared.sentinel_client import SentinelCoreClient

import command_router
import core_call_bridge
import core_gateway
import discord_commands
import discord_internal_notify
import discord_renderer
import discord_router_bridge
import embed_builders
from reaction_status import MessageReactionLifecycle
import music_dispatch
import pathfinder_bridge
import pathfinder_cli
import pathfinder_error_mapper
from reply_delivery import DiscordWebhookDeliveryAdapter
import response_renderer
import self_profile_command
from action_token import derive_signing_secret
from core_port import HttpCoreAdapter
from sentinel_app import AccessPolicy, SentinelApp
from surface_model import ActorContext, SurfaceCapabilities, UploadedFile

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _read_secret(name: str, env_fallback: str = "") -> str:
    """Read a Docker secret from /run/secrets/<name>.
    Falls back to env_fallback value (for local dev without Docker secrets)."""
    path = f"/run/secrets/{name}"
    try:
        with open(path) as f:
            return f.read().strip()
    except FileNotFoundError:
        return env_fallback


# Public API for this module (consumed by tests and future integrations)
__all__ = [
    "handle_sentask_subcommand",
    "_SUBCOMMAND_PROMPTS",
    "_PLUGIN_PROMPTS",
    "_persist_thread_id",
]

DISCORD_BOT_TOKEN: str = _read_secret("discord_bot_token", os.environ.get("DISCORD_BOT_TOKEN", ""))
SENTINEL_API_KEY: str = _read_secret("sentinel_api_key", os.environ.get("SENTINEL_API_KEY", ""))
SENTINEL_CORE_URL = os.environ.get("SENTINEL_CORE_URL", "http://sentinel-core:8000")
DISCORD_ALLOWED_CHANNELS_RAW = os.environ.get("DISCORD_ALLOWED_CHANNELS", "")

# Parse optional channel allowlist (empty string = all channels allowed)
ALLOWED_CHANNEL_IDS: set[int] = set()
if DISCORD_ALLOWED_CHANNELS_RAW.strip():
    ALLOWED_CHANNEL_IDS = {
        int(cid.strip())
        for cid in DISCORD_ALLOWED_CHANNELS_RAW.split(",")
        if cid.strip().isdigit()
    }

# 260427-vl1: admin-only gate for destructive ops (:vault-sweep). Fail-closed.
# Empty/unset env → no admins. "*" → open to all. Otherwise comma-separated
# Discord user IDs.
SENTINEL_ADMIN_USER_IDS_RAW = os.environ.get("SENTINEL_ADMIN_USER_IDS", "")
ADMIN_USER_IDS: "frozenset[str] | str"
if SENTINEL_ADMIN_USER_IDS_RAW.strip() == "*":
    ADMIN_USER_IDS = "*"
else:
    ADMIN_USER_IDS = frozenset(
        uid.strip() for uid in SENTINEL_ADMIN_USER_IDS_RAW.split(",") if uid.strip()
    )


def _is_admin(user_id: str) -> bool:
    """Fail-closed admin gate: empty allowlist refuses all."""
    if ADMIN_USER_IDS == "*":
        return True
    return bool(ADMIN_USER_IDS) and user_id in ADMIN_USER_IDS

# WR-04 fix: dedicated Foundry roll notification channel (avoids min()-by-snowflake heuristic)
_NOTIFY_CHANNEL_ID_RAW = os.environ.get("DISCORD_NOTIFY_CHANNEL_ID", "")
NOTIFY_CHANNEL_ID: int | None = int(_NOTIFY_CHANNEL_ID_RAW) if _NOTIFY_CHANNEL_ID_RAW.isdigit() else None

DISCORD_MESSAGE_CONTENT_MODE = os.environ.get("DISCORD_MESSAGE_CONTENT", "auto").strip().lower()
if DISCORD_MESSAGE_CONTENT_MODE not in {"auto", "enabled", "disabled"}:
    DISCORD_MESSAGE_CONTENT_MODE = "auto"
_DEV_GUILD_ID_RAW = os.environ.get("DISCORD_DEV_GUILD_ID", "").strip()
DISCORD_DEV_GUILD_ID: int | None = int(_DEV_GUILD_ID_RAW) if _DEV_GUILD_ID_RAW.isdigit() else None
_ACTION_SIGNING_SECRET = derive_signing_secret(
    os.environ.get("DISCORD_ACTION_SECRET", ""),
    SENTINEL_API_KEY,
)

# Track thread IDs created by this bot instance so on_message knows which to respond to.
# Uses the parent channel ID set for allowlist checks on thread replies.
SENTINEL_THREAD_IDS: set[int] = set()

# 38-onboarding: guards the startup profile-incomplete nudge to at most one post
# per process boot. In-process only — does NOT persist across bot restarts, so
# a still-incomplete profile will nudge again on the next boot (acceptable: it
# never nags twice within the SAME boot, which is the requirement).
_ONBOARDING_NUDGE_POSTED = False

# Module-level SentinelCoreClient — shared across all interactions
_sentinel_client = SentinelCoreClient(
    base_url=SENTINEL_CORE_URL,
    api_key=SENTINEL_API_KEY,
    timeout=200.0,
)

# Subcommand help text (D-08 — grouped by category)
SUBCOMMAND_HELP = """\
**Sentinel 2nd Brain Commands** — prefix with `:` inside a /sen thread:

**Standard Commands**
`:help` — show this command list
`:capture <text>` — extract insights from source material; route to inbox/
`:onboard` — answer a few short questions to fill in your self/ profile
`:music` — music practice, lesson, and idea logging (`:music help`)
`:seed <text>` — drop raw content into inbox/ with zero friction
`:ralph` — batch process inbox/ queue (Reduce + Reflect)
`:pipeline` — run full 6 Rs pipeline (Record → Reduce → Reflect → Reweave → Verify → Rethink)
`:connect <note title>` — find connections for a note; add wikilink to hub MOC
`:reweave` — backward pass: update older notes with recent vault additions
`:review <note title>` — verify note quality (claim title, schema, wikilinks)
`:check` — validate schema compliance across all notes/
`:rethink` — review observations and tensions; triage each
`:refactor` — suggest vault restructuring improvements
`:tasks` — show ops/queue/ task queue
`:stats` — vault metrics (note count, orphans, link density)
`:graph [query]` — graph analysis (orphans, triangles, density, backlinks)
`:next` — surface what needs attention based on vault state
`:learn <topic>` — research a topic and grow the knowledge graph
`:remember <observation>` — capture a methodology learning to ops/observations/
`:revisit <note title>` — revisit and update an old note

**Plugin Commands** (prefix `:plugin:`)
`:plugin:help` — contextual guidance on commands and when to use each
`:plugin:health` — full vault diagnostics
`:plugin:ask <question>` — query the methodology knowledge base
`:plugin:architect` — research-backed vault evolution advice
`:plugin:setup` — create initial vault structure
`:plugin:tutorial` — interactive walkthrough of the 2nd brain system
`:plugin:upgrade` — check for methodology improvements
`:plugin:reseed` — principled vault restructuring
`:plugin:add-domain <domain>` — extend vault with a new domain area
`:plugin:recommend` — architecture advice for current vault state

Regular messages (no `:` prefix) go straight to the AI.
"""

# Map subcommand names to the prompt sent to Core (standard no-arg commands)
_SUBCOMMAND_PROMPTS: dict[str, str] = {
    # Existing commands
    "next": "What should I work on next based on my current goals?",
    "health": "Run a health check on my vault and report orphan notes, stale goals, neglected gear.",
    "goals": "Show me my current active goals.",
    "reminders": "What are my current time-bound reminders?",
    # ralph/pipeline/reweave/rethink/refactor rewired to real /vault/pipeline/*
    # endpoints in Phase 46-07 — dead fixed-prompt entries removed (Phase 45-07
    # "drop dead prompts" precedent).
    "tasks": "Show the ops/queue/ task queue. List pending items by status.",
}

# Map plugin subcommand names to the prompt sent to Core (plugin: prefix commands)
_PLUGIN_PROMPTS: dict[str, str] = {
    "help": "List all available Sentinel 2nd brain commands grouped by category with one-line descriptions.",
    "health": "Run full vault diagnostics: orphan notes, dangling wiki links, hub coherence, stale content. Return a structured health report.",
    "architect": "Review the current vault structure and provide research-backed advice for evolution.",
    "setup": "Create the initial vault structure for the 2nd brain system: self/, notes/, ops/, inbox/, templates/ directories with stub files.",
    "tutorial": "Walk me through the 2nd brain system interactively — explain each command and when to use it.",
    "upgrade": "Check for methodology improvements based on recent usage patterns and observations.",
    "reseed": "Perform a principled vault restructuring based on accumulated observations.",
    "recommend": "Analyze the current vault state and provide architecture advice.",
}


async def _call_core(user_id: str, message: str) -> str:
    return await core_call_bridge.call_core_message(
        sent_client=_sentinel_client,
        user_id=user_id,
        message=message,
    )


# --- 260427-vl1: note-import + inbox + vault-sweep helpers ---

_NOTE_CLOSED_VOCAB: frozenset[str] = frozenset(
    {"learning", "accomplishment", "journal", "reference", "observation", "noise", "unsure"}
)


def _format_classify_response(data: dict) -> str:
    return core_gateway.format_classify_response(data)


async def _call_core_note(user_id: str, content: str, topic: str | None) -> str:
    return await core_gateway.call_core_note(
        user_id=user_id,
        content=content,
        topic=topic,
        sentinel_client=_sentinel_client,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_inbox_list(user_id: str) -> str:
    return await core_gateway.call_core_inbox_list(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_inbox_classify(user_id: str, entry_n: int, topic: str) -> str:
    return await core_gateway.call_core_inbox_classify(
        user_id=user_id,
        entry_n=entry_n,
        topic=topic,
        note_closed_vocab=_NOTE_CLOSED_VOCAB,
        sentinel_client=_sentinel_client,
    )


async def _call_core_inbox_discard(user_id: str, entry_n: int) -> str:
    return await core_gateway.call_core_inbox_discard(
        user_id=user_id,
        entry_n=entry_n,
        sentinel_client=_sentinel_client,
    )


async def _call_core_sweep_start(
    user_id: str, force_reclassify: bool = False, dry_run: bool = False
) -> str:
    return await core_gateway.call_core_sweep_start(
        user_id=user_id,
        force_reclassify=force_reclassify,
        dry_run=dry_run,
        sentinel_client=_sentinel_client,
    )


async def _call_core_sweep_status(user_id: str) -> str:
    return await core_gateway.call_core_sweep_status(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_migrate_start(user_id: str, dry_run: bool = True) -> str:
    return await core_gateway.call_core_migrate_start(
        user_id=user_id,
        dry_run=dry_run,
        sentinel_client=_sentinel_client,
    )


async def _call_core_migrate_status(user_id: str) -> str:
    return await core_gateway.call_core_migrate_status(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_pipeline_start(user_id: str, mode: str) -> str:
    return await core_gateway.call_core_pipeline_start(
        user_id=user_id,
        mode=mode,
        sentinel_client=_sentinel_client,
    )


async def _call_core_pipeline_status(user_id: str) -> str:
    return await core_gateway.call_core_pipeline_status(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_graph(user_id: str) -> str:
    return await core_gateway.call_core_graph(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_stats(user_id: str) -> str:
    return await core_gateway.call_core_stats(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


async def _call_core_check(user_id: str) -> str:
    return await core_gateway.call_core_check(
        user_id=user_id,
        core_url=SENTINEL_CORE_URL,
        api_key=SENTINEL_API_KEY,
    )


# Relation types valid for :pf npc relate (D-13 — closed enum)
_VALID_RELATIONS = frozenset({"knows", "trusts", "hostile-to", "allied-with", "fears", "owes-debt"})

# IN-01: supported `:pf <noun>` top-level categories. Referenced from both
# the noun guard in _pf_dispatch and the usage/unknown-noun error strings
# so adding a new noun (e.g. `spell`) is a one-line change rather than a
# scavenger hunt through two mirrored literals.
_PF_NOUNS = pathfinder_cli.PF_NOUNS  # 260427-cui: ingest added; cartosia kept as deprecation alias


class RecapView(discord.ui.View):
    """Discord View with a 'Recap last session' button for session start (D-08, D-11).

    Constructed by the session 'start' verb handler when a prior ended session exists.
    The caller MUST set view.message = msg AFTER await channel.send(..., view=self) returns —
    do NOT set it before send(), or on_timeout will call None.edit() (PATTERNS.md anti-pattern).

    timeout=180.0 (D-11) — ephemeral, no bot-restart re-registration needed.
    """

    def __init__(self, recap_text: str):
        super().__init__(timeout=180.0)  # NEVER use timeout=None — would require re-registration
        self.recap_text = recap_text
        self.message = None  # set by caller after send() returns

    @discord.ui.button(label="Recap last session", style=discord.ButtonStyle.primary)
    async def recap_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="Last session recap",
            description=self.recap_text,
            color=discord.Color.blue(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        self.stop()
        if self.message:
            try:
                await self.message.edit(view=None)
            except Exception:
                pass

    async def on_timeout(self) -> None:
        if self.message:
            try:
                await self.message.edit(
                    content="Recap timed out — use `:pf session start --recap` to recap later.",
                    embed=None,
                    view=None,
                )
            except Exception:
                pass

# Phase 31 dialogue: pair `:pf npc say ...` user messages with their bot quote-block replies
# in a thread. Capture group 1 = names (must NOT contain newlines or pipes — they delimit the
# NPC list from the party line). Group 2 = everything after pipe; DOTALL lets it span newlines
# so a multi-line party_line is tolerated. Anchoring group 1 with [^\n|]+? prevents a crafted
# `:pf npc say Varek\nextra | text` from leaking newlines into the parsed NPC name list
# (WR-02 defence-in-depth; server-side _validate_npc_name already rejects control chars).
_SAY_PATTERN = re.compile(r"^:pf\s+npc\s+say\s+([^\n|]+?)\s*\|(.*)$", re.IGNORECASE | re.DOTALL)
_QUOTE_PATTERN = re.compile(r"^>\s+(.+)$", re.MULTILINE)


def _render_say_response(result: dict) -> str:
    """Format /npc/say response as stacked markdown quote blocks (D-03, D-18).

    - Each reply prefixed with `> ` (Discord quote markdown).
    - If `warning` is set (≥5 NPCs), prepend it with a blank-line separator.
    """
    replies = result.get("replies") or []
    warning = result.get("warning")
    lines: list[str] = []
    if warning:
        lines.append(warning)
        lines.append("")
    for r in replies:
        lines.append(f"> {r.get('reply', '')}")
    return "\n".join(lines) if lines else "_(no reply generated)_"


async def _extract_thread_history(
    thread,
    current_npc_names: set,
    bot_user_id: int,
    limit: int = 50,
) -> list:
    """Walk thread oldest→newest; pair `:pf npc say ...` user messages with the immediate
    bot quote-block reply. Filter to turns where any currently-named NPC appeared (D-13).

    `thread` is duck-typed: any object with an async `history(limit, oldest_first)` method.
    Filters on `bot_user_id` (not generic `.author.bot`) to avoid picking up other bots.
    """
    msgs = [m async for m in thread.history(limit=limit, oldest_first=True)]
    turns: list = []
    normalized_current = {n.lower() for n in current_npc_names}
    i = 0
    while i < len(msgs) - 1:
        m = msgs[i]
        if getattr(m.author, "bot", False) or not getattr(m, "content", None):
            i += 1
            continue
        match = _SAY_PATTERN.match(m.content.strip())
        if not match:
            i += 1
            continue
        name_list = [n.strip() for n in match.group(1).split(",") if n.strip()]
        name_list_lower = {n.lower() for n in name_list}
        party_line = match.group(2).strip()
        if not (name_list_lower & normalized_current):
            i += 1
            continue
        next_msg = msgs[i + 1]
        if getattr(next_msg.author, "id", None) != bot_user_id:
            i += 1
            continue
        quote_lines = _QUOTE_PATTERN.findall(getattr(next_msg, "content", "") or "")
        if not quote_lines:
            i += 2
            continue
        # WR-05: if the bot reply contained a different number of quote lines
        # than the user named NPCs (e.g. an embedded newline-then-`>` inside
        # an NPC reply inflated _QUOTE_PATTERN.findall), skip the turn rather
        # than mis-attributing quotes to `?` placeholder NPCs. Memory is
        # best-effort — dropping a malformed pairing is safer than half-
        # attributing it and misrouting scene-membership filtering downstream.
        if len(quote_lines) != len(name_list):
            logger.debug(
                "thread-history pair mismatch: %d names vs %d quote lines; skipping turn",
                len(name_list), len(quote_lines),
            )
            i += 2
            continue
        replies = [
            {"npc": name_list[idx], "reply": line}
            for idx, line in enumerate(quote_lines)
        ]
        turns.append({"party_line": party_line, "replies": replies})
        i += 2
    return turns


def build_stat_embed(data: dict) -> "discord.Embed":
    return embed_builders.build_stat_embed(data)


def build_foundry_roll_embed(data: dict) -> "discord.Embed":
    return embed_builders.build_foundry_roll_embed(data)


def build_harvest_embed(data: dict) -> "discord.Embed":
    return embed_builders.build_harvest_embed(data)


def build_session_embed(data: dict) -> "discord.Embed":
    return embed_builders.build_session_embed(data)


def build_ruling_embed(data: dict) -> "discord.Embed":
    return embed_builders.build_ruling_embed(data)


async def _music_dispatch(
    args: str,
    user_id: str,
    channel=None,
    author_display_name: str | None = None,
) -> str:
    """Route ``:music`` subcommands to music_dispatch."""
    async with httpx.AsyncClient() as http_client:
        return await music_dispatch.dispatch_music(
            args=args,
            user_id=user_id,
            channel=channel,
            author_display_name=author_display_name,
            sentinel_client=_sentinel_client,
            http_client=http_client,
            core_url=SENTINEL_CORE_URL,
            api_key=SENTINEL_API_KEY,
        )


async def _onboard_dispatch(
    args: str,
    user_id: str,
    channel=None,
    author_display_name: str | None = None,
) -> "str | dict":
    """Route ``:onboard`` / ``:onboard cancel`` to self_profile_command.

    Owns its own httpx.AsyncClient (mirrors _pf_dispatch) so command_router
    stays free of HTTP client lifecycle concerns.
    """
    async with httpx.AsyncClient() as http_client:
        return await self_profile_command.dispatch_onboard(
            args=args,
            user_id=user_id,
            channel=channel,
            author_display_name=author_display_name,
            sentinel_client=_sentinel_client,
            http_client=http_client,
            core_url=SENTINEL_CORE_URL,
            api_key=SENTINEL_API_KEY,
        )


async def _pf_dispatch(
    args: str,
    user_id: str,
    attachments: list | None = None,
    channel=None,
    author_display_name: str | None = None,
) -> "str | dict":
    """Route ':pf <noun> <verb> <rest>' to pathfinder module endpoints.

    Called from handle_sentask_subcommand when subcmd == 'pf' (D-04).
    Uses post_to_module() on SentinelCoreClient — NOT _call_core() (D-03).

    Return type widened in Phase 30: text-only verbs (create/update/show/relate/
    import/token) return str; rich-response verbs (export/stat/pdf) return a typed
    dict {"type": "file"|"embed", ...} that the on_message and /sen handlers
    dispatch to discord.File / discord.Embed.

    `channel` (Phase 31, WR-01 fix): the Discord channel the command came from.
    When it is a `discord.Thread`, the `say` branch walks it for DLG-03 memory
    (D-11..D-14). Callers that do not pass a channel (tests, slash path without a
    thread) get empty history — the branch degrades gracefully.
    """
    async with httpx.AsyncClient() as http_client:
        return await pathfinder_bridge.dispatch_pf(
            args=args,
            user_id=user_id,
            attachments=attachments,
            channel=channel,
            bot_user=getattr(bot, "user", None),
            parse_pf_args=pathfinder_cli.parse_pf_args,
            sent_client=_sentinel_client,
            http_client=http_client,
            is_admin=_is_admin,
            valid_relations=_VALID_RELATIONS,
            builders={
                "build_harvest_embed": build_harvest_embed,
                "build_ruling_embed": build_ruling_embed,
                "recap_view_cls": RecapView,
                "build_session_embed": build_session_embed,
                "build_stat_embed": build_stat_embed,
                "render_say_response": _render_say_response,
            },
            extract_thread_history=_extract_thread_history,
            map_http_status=pathfinder_error_mapper.map_http_status,
            log_error=logger.error,
            author_display_name=author_display_name,
        )


async def _route_message(
    user_id: str,
    message: str,
    attachments: list | None = None,
    channel=None,
    author_display_name: str | None = None,
) -> "str | dict":
    # Phase 38 D-01: route through the bridge with sentinel_client + a fresh
    # httpx.AsyncClient so the dialog_router pre-gate can run. on_message body
    # remains untouched (D-04); only this call site gains additive kwargs.
    async with httpx.AsyncClient() as http_client:
        return await discord_router_bridge.route_message(
            user_id=user_id,
            message=message,
            attachments=attachments,
            channel=channel,
            command_router=command_router,
            handle_subcommand=handle_sentask_subcommand,
            call_core=_call_core,
            subcommand_help=SUBCOMMAND_HELP,
            sentinel_client=_sentinel_client,
            http_client=http_client,
            author_display_name=author_display_name,
        )


async def handle_sentask_subcommand(
    subcmd: str,
    args: str,
    user_id: str,
    attachments: list | None = None,
    channel=None,
    author_display_name: str | None = None,
) -> "str | dict":
    return await discord_router_bridge.handle_subcommand(
        subcmd=subcmd,
        args=args,
        user_id=user_id,
        attachments=attachments,
        channel=channel,
        command_router=command_router,
        kwargs={
            "pf_dispatch": _pf_dispatch,
            "author_display_name": author_display_name,
            "call_core": _call_core,
            "call_core_note": _call_core_note,
            "call_core_inbox_list": _call_core_inbox_list,
            "call_core_inbox_classify": _call_core_inbox_classify,
            "call_core_inbox_discard": _call_core_inbox_discard,
            "call_core_sweep_start": _call_core_sweep_start,
            "call_core_sweep_status": _call_core_sweep_status,
            "call_core_graph": _call_core_graph,
            "call_core_stats": _call_core_stats,
            "call_core_check": _call_core_check,
            "call_core_pipeline_start": _call_core_pipeline_start,
            "call_core_pipeline_status": _call_core_pipeline_status,
            "call_core_migrate_start": _call_core_migrate_start,
            "call_core_migrate_status": _call_core_migrate_status,
            "onboard_dispatch": _onboard_dispatch,
            "music_dispatch": _music_dispatch,
            "is_admin": _is_admin,
            "note_closed_vocab": _NOTE_CLOSED_VOCAB,
            "plugin_prompts": _PLUGIN_PROMPTS,
            "subcommand_prompts": _SUBCOMMAND_PROMPTS,
            "subcommand_help": SUBCOMMAND_HELP,
        },
    )


async def _persist_thread_id(thread_id: int) -> None:
    """Append thread ID to ops/discord-threads.md using PATCH (append). Best-effort."""
    obsidian_url = os.environ.get("OBSIDIAN_API_URL", "http://host.docker.internal:27123")
    obsidian_key = _read_secret("obsidian_api_key", os.environ.get("OBSIDIAN_API_KEY", ""))
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.patch(
                f"{obsidian_url}/vault/ops/discord-threads.md",
                headers={
                    "Authorization": f"Bearer {obsidian_key}",
                    "Content-Type": "text/markdown",
                    "Obsidian-API-Content-Insertion-Position": "end",
                },
                content=f"{thread_id}\n".encode("utf-8"),
            )
    except Exception as exc:
        logger.warning("Failed to persist thread ID %s: %s", thread_id, exc)


class SentinelBot(discord.Client):
    """Discord client with native Interactions, Components V2, Modals V2, and optional thread chat."""

    def __init__(self, *, message_content: bool | None = None) -> None:
        if message_content is None:
            message_content = DISCORD_MESSAGE_CONTENT_MODE != "disabled"
        intents = discord.Intents.default()
        intents.message_content = message_content
        super().__init__(intents=intents)
        self.has_message_content = message_content
        self.tree = app_commands.CommandTree(self)
        self._internal_runner: "web.AppRunner | None" = None  # D-14: aiohttp internal server
        self._core_http = httpx.AsyncClient(timeout=200.0)
        self._core_adapter = HttpCoreAdapter(
            base_url=SENTINEL_CORE_URL,
            api_key=SENTINEL_API_KEY,
            client=self._core_http,
        )
        self._delivery_adapter = DiscordWebhookDeliveryAdapter()
        self.surface_app = SentinelApp(
            self._core_adapter,
            signing_secret=_ACTION_SIGNING_SECRET,
            policy=AccessPolicy(admin_ids=ADMIN_USER_IDS),
        )
        discord_commands.register_commands(
            self.tree,
            dispatch=self.handle_surface_action,
            allowed_channel_ids=ALLOWED_CHANNEL_IDS,
        )

    async def handle_surface_action(
        self,
        interaction: discord.Interaction,
        action: str,
        params: dict,
        files: tuple[UploadedFile, ...] = (),
    ) -> None:
        ctx = discord_commands.build_actor_context(
            interaction, has_message_content=self.has_message_content
        )
        response = await self.surface_app.invoke_async(ctx, action, params, files=files)
        await discord_renderer.send_surface_response(
            interaction,
            response,
            signing_secret=_ACTION_SIGNING_SECRET,
            on_modal_submit=self.handle_surface_token,
            on_thread_created=self._record_created_thread,
            delivery_adapter=self._delivery_adapter,
        )

    async def handle_surface_token(
        self,
        interaction: discord.Interaction,
        raw_token: str,
        submission: dict | None = None,
        files: tuple[UploadedFile, ...] = (),
    ) -> None:
        ctx = discord_commands.build_actor_context(
            interaction, has_message_content=self.has_message_content
        )
        response = await self.surface_app.invoke_token_async(ctx, raw_token, submission, files=files)
        await discord_renderer.send_surface_response(
            interaction,
            response,
            signing_secret=_ACTION_SIGNING_SECRET,
            on_modal_submit=self.handle_surface_token,
            on_thread_created=self._record_created_thread,
            delivery_adapter=self._delivery_adapter,
        )

    async def _record_created_thread(self, thread_id: int) -> None:
        SENTINEL_THREAD_IDS.add(thread_id)
        await _persist_thread_id(thread_id)

    def _resolve_target_channel(self, channel_id: int):
        channel = self.get_channel(channel_id)
        if channel is not None:
            return channel
        get_partial = getattr(self, "get_partial_messageable", None)
        if callable(get_partial):
            return get_partial(channel_id)
        return None

    async def setup_hook(self) -> None:
        """Called once per process startup — registers dynamic items, syncs commands, starts notify server."""
        add_dyn = getattr(self, "add_dynamic_items", None)
        if callable(add_dyn):
            add_dyn(
                discord_renderer.SentinelActionButton,
                discord_renderer.SentinelActionSelect,
            )

        if DISCORD_DEV_GUILD_ID is not None:
            dev_guild = discord.Object(id=DISCORD_DEV_GUILD_ID)
            self.tree.copy_global_to(guild=dev_guild)
            dev_synced = await self.tree.sync(guild=dev_guild)
            logger.info(
                "Instant dev-guild sync complete (%d commands -> guild %d)",
                len(dev_synced) if dev_synced else 0,
                DISCORD_DEV_GUILD_ID,
            )

        synced_commands = await self.tree.sync()
        synced_count = len(synced_commands) if synced_commands else 0
        logger.info(
            "Slash commands synced to Discord API: %d command(s) registered "
            "(global sync — up to 1hr propagation to all servers).",
            synced_count,
        )
        if synced_count == 0:
            logger.warning(
                "tree.sync() returned 0 commands — verify bot has applications.commands scope."
            )
        # Load persisted thread IDs from vault (D-04)
        obsidian_url = os.environ.get("OBSIDIAN_API_URL", "http://host.docker.internal:27123")
        obsidian_key = _read_secret("obsidian_api_key", os.environ.get("OBSIDIAN_API_KEY", ""))
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{obsidian_url}/vault/ops/discord-threads.md",
                    headers={"Authorization": f"Bearer {obsidian_key}"},
                )
                if resp.status_code == 200:
                    for line in resp.text.splitlines():
                        line = line.strip()
                        if line.isdigit():
                            SENTINEL_THREAD_IDS.add(int(line))
                    logger.info("Loaded %d persisted thread IDs", len(SENTINEL_THREAD_IDS))
                elif resp.status_code == 404:
                    logger.info("No discord-threads.md yet — starting fresh")
                else:
                    logger.warning("Unexpected status %d loading thread IDs", resp.status_code)
        except Exception as exc:
            logger.warning("Could not load thread IDs from vault: %s", exc)

        # D-14: Start internal aiohttp notification server for Foundry VTT event ingest (Phase 35)
        internal_port = int(os.environ.get("DISCORD_BOT_INTERNAL_PORT", "8001"))
        _aiohttp_app = web.Application()
        _aiohttp_app.router.add_post("/internal/notify", self._handle_internal_notify)
        self._internal_runner = web.AppRunner(_aiohttp_app)
        await self._internal_runner.setup()
        site = web.TCPSite(self._internal_runner, "0.0.0.0", internal_port)  # CR-01 fix: bind all interfaces so pf2e-module can reach via Docker bridge
        await site.start()
        logger.info("Internal notification server started on port %d", internal_port)

        await self._maybe_post_onboarding_nudge()

    async def _maybe_post_onboarding_nudge(self) -> None:
        """Post a single onboarding invitation on startup if the self/ profile is incomplete."""
        global _ONBOARDING_NUDGE_POSTED
        if _ONBOARDING_NUDGE_POSTED:
            return
        _ONBOARDING_NUDGE_POSTED = True
        try:
            status = await core_gateway.call_core_profile_status(
                core_url=SENTINEL_CORE_URL, api_key=SENTINEL_API_KEY
            )
            if status is None:
                logger.info("onboarding nudge: core unreachable — skipping")
                return
            if status.get("complete"):
                return
            unfilled = status.get("unfilled") or []
            if not unfilled:
                return

            channel_id = discord_internal_notify.resolve_notify_channel_id(
                NOTIFY_CHANNEL_ID, ALLOWED_CHANNEL_IDS
            )
            if channel_id is None:
                logger.info(
                    "onboarding nudge: no DISCORD_NOTIFY_CHANNEL_ID / "
                    "DISCORD_ALLOWED_CHANNELS configured — skipping"
                )
                return
            channel = self._resolve_target_channel(channel_id)
            if channel is None:
                logger.info(
                    "onboarding nudge: channel %d not found or not cached — skipping",
                    channel_id,
                )
                return
            n = len(unfilled)
            await channel.send(
                f"Your 2nd-brain profile isn't fully set up yet ({n} file"
                f"{'s' if n != 1 else ''} unfilled). Run `/vault onboard` (or `:onboard`) to fill it "
                "in — short factual answers are all it needs."
            )
        except Exception as exc:
            logger.warning("onboarding nudge failed (non-fatal): %s", exc)

    async def _handle_internal_notify(self, request: "web.Request") -> "web.Response":
        """Handle POST /internal/notify from pf2e-module (D-14, FVT-02)."""
        key = request.headers.get("X-Sentinel-Key", "")
        if key != SENTINEL_API_KEY:
            return web.Response(status=401)
        try:
            data = await request.json()
        except Exception:
            return web.Response(status=400)

        channel_id = discord_internal_notify.resolve_notify_channel_id(NOTIFY_CHANNEL_ID, ALLOWED_CHANNEL_IDS)
        if channel_id is None:
            logger.warning("_handle_internal_notify: no DISCORD_ALLOWED_CHANNELS configured")
            return web.Response(status=500)

        channel = self._resolve_target_channel(channel_id)
        if channel is None:
            logger.warning(
                "_handle_internal_notify: channel %d not found or not cached", channel_id
            )
            return web.Response(status=500)

        card = self.surface_app.render_notification(data)
        if card is None:
            logger.info("_handle_internal_notify: unsupported event_type %r — ignoring", data.get("event_type"))
            return web.Response(status=200)
        try:
            view, files = discord_renderer.compile_layout_view(card, signing_secret=_ACTION_SIGNING_SECRET)
            await channel.send(view=view, files=files)
        except Exception as exc:
            logger.error("_handle_internal_notify: channel.send failed: %s", exc)
            return web.Response(status=500)

        return web.Response(status=200)

    async def on_ready(self) -> None:
        user = self.user
        logger.info("Sentinel bot ready: %s (id=%s)", user, user.id if user else "unknown")

    async def _reply_conversational_zero_intent(self, message: discord.Message, prompt: str) -> None:
        is_dm = isinstance(message.channel, discord.DMChannel)
        guild = getattr(message.channel, "guild", None)
        workspace_id = str(guild.id) if guild is not None else None
        is_thread = isinstance(message.channel, discord.Thread) or getattr(message.channel, "parent_id", None) is not None
        raw_channel_id = str(message.channel.id)
        parent_id = getattr(message.channel, "parent_id", None)
        effective_channel_id = str(parent_id) if (is_thread and parent_id is not None) else raw_channel_id
        thread_id = raw_channel_id if is_thread else None
        ctx = ActorContext(
            user_id=str(message.author.id),
            display_name=getattr(message.author, "display_name", None),
            conversation_id=raw_channel_id,
            surface=SurfaceCapabilities(
                can_create_thread=False,
                has_message_content=self.has_message_content,
                is_dm=is_dm,
                is_user_install=False,
            ),
            workspace_id=workspace_id,
            channel_id=effective_channel_id,
            thread_id=thread_id,
        )
        async with MessageReactionLifecycle(message, bot_user=self.user) as reaction_status:
            async with message.channel.typing():
                await reaction_status.mark_thinking()
                response = await self.surface_app.invoke_async(ctx, "sen.chat", {"prompt": prompt})
                if hasattr(response, "work"):
                    final = await response.work()
                    await reaction_status.mark_typing()
                    if isinstance(final, discord_renderer.FilePayload):
                        import io
                        await message.channel.send(file=discord.File(io.BytesIO(final.data), filename=final.filename))
                    else:
                        view, files = discord_renderer.compile_layout_view(final, signing_secret=_ACTION_SIGNING_SECRET)
                        await self._delivery_adapter.send_card(
                            message.channel,
                            view,
                            files,
                            persona_name=final.persona_name,
                            persona_avatar_url=final.persona_avatar_url,
                        )

    async def on_message(self, message: discord.Message) -> None:
        """Handle Bot DMs, @mentions (zero MESSAGE_CONTENT), and optional Sentinel thread replies."""
        if message.author.bot:
            return

        # Zero-intent conversational baseline: Bot DMs and direct @mentions
        if isinstance(message.channel, discord.DMChannel):
            prompt = (message.content or "").strip()
            if prompt:
                await self._reply_conversational_zero_intent(message, prompt)
            return

        bot_user = self.user
        mentions = getattr(message, "mentions", ()) or ()
        if bot_user is not None and bot_user in mentions and not isinstance(message.channel, discord.Thread):
            if ALLOWED_CHANNEL_IDS and message.channel.id not in ALLOWED_CHANNEL_IDS:
                return
            cleaned = re.sub(rf"<@!?{bot_user.id}>", "", message.content or "").strip()
            if cleaned:
                await self._reply_conversational_zero_intent(message, cleaned)
            return

        if not self.has_message_content:
            return

        # Only act on messages inside public threads
        if not isinstance(message.channel, discord.Thread):
            return

        # Only respond in threads we created — check in-memory set first, then fall
        # back to owner_id for restart-survivable behaviour (D-04 restart fix).
        thread = message.channel
        is_sentinel_thread = (
            thread.id in SENTINEL_THREAD_IDS
            or (self.user is not None and thread.owner_id == self.user.id)
        )
        if not is_sentinel_thread:
            return

        # Re-persist thread ID if it was recovered via owner_id fallback so future
        # restarts populate SENTINEL_THREAD_IDS from the Obsidian cache.
        if thread.id not in SENTINEL_THREAD_IDS:
            SENTINEL_THREAD_IDS.add(thread.id)
            asyncio.create_task(_persist_thread_id(thread.id))

        user_id = str(message.author.id)
        logger.info("Thread reply from %s in thread %s: %s", user_id, message.channel.id, message.content[:60])

        # typing() auto-renews the typing indicator every 10s while the event loop is responsive.
        async with MessageReactionLifecycle(message, bot_user=self.user) as reaction_status:
            async with message.channel.typing():
                await reaction_status.mark_thinking()
                ai_response = await _route_message(
                    user_id,
                    message.content,
                    attachments=list(message.attachments),
                    channel=message.channel,
                    author_display_name=getattr(message.author, "display_name", None),
                )

            await reaction_status.mark_typing()
            await response_renderer.send_rendered_response(message.channel.send, ai_response)

    async def close(self) -> None:
        """Clean up aiohttp internal server and Core HTTP client before closing discord client."""
        if self._internal_runner:
            await self._internal_runner.cleanup()
        if getattr(self, "_core_http", None) is not None:
            await self._core_http.aclose()
        await super().close()


bot = SentinelBot()


def main() -> None:
    try:
        bot.run(DISCORD_BOT_TOKEN)
    except discord.PrivilegedIntentsRequired:
        if DISCORD_MESSAGE_CONTENT_MODE != "auto":
            raise
        logger.warning(
            "Gateway rejected MESSAGE_CONTENT privileged intent (4014) — "
            "falling back to zero-intent mode (Slash + Context Menus + Modals + DMs + @mentions)."
        )
        fallback_bot = SentinelBot(message_content=False)
        fallback_bot.run(DISCORD_BOT_TOKEN)


if __name__ == "__main__":
    main()
