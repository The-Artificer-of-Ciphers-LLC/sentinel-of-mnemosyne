"""Deep Discord-free application module owning Sentinel commands, forms, cards, and auth."""

from __future__ import annotations

import base64
import logging
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

import music_contract
import music_dispatch
import pathfinder_foundry_adapter
import pathfinder_foundry_contract
import pathfinder_harvest_contract
import pathfinder_ingest_contract
import pathfinder_npc_contract
import pathfinder_player_contract
import pathfinder_rule_contract
import pathfinder_session_contract
from action_token import ActionToken, TokenExpiredError, TokenInvalidError
from channel_admin_surface import ChannelAdminSurface
from core_port import CoreError, CoreHttpError, CorePort, CoreTimeoutError, CoreUnreachableError
from surface_router import SurfaceRouter
from surface_model import (
    ActionButton,
    ActionRowBlock,
    ActionSelect,
    ActorContext,
    Card,
    CardBlock,
    Deferred,
    FieldGrid,
    FilePayload,
    FormSpec,
    ModalField,
    OpenForm,
    SelectOptionSpec,
    SeparatorBlock,
    SurfaceResponse,
    TextSection,
    UploadedFile,
)

logger = logging.getLogger(__name__)

NOTE_CLOSED_VOCAB: tuple[str, ...] = (
    "learning",
    "accomplishment",
    "journal",
    "reference",
    "observation",
    "noise",
    "unsure",
)

VALID_RELATIONS: frozenset[str] = frozenset(
    {"knows", "trusts", "hostile-to", "allied-with", "fears", "owes-debt"}
)

_PROFILE_FIELDS: tuple[tuple[str, str, str, str], ...] = (
    ("i", "self/identity.md", "# Identity", "Who are you? (name, role, essentials)"),
    ("m", "self/methodology.md", "# Methodology", "How do you like to work or think?"),
    ("g", "self/goals.md", "# Goals", "What are your current top goals?"),
    ("r", "self/relationships.md", "# Relationships", "Key people or relationships?"),
)
_PROFILE_BY_CODE = {code: (path, heading, label) for code, path, heading, label in _PROFILE_FIELDS}
_CODE_BY_PROFILE = {path: code for code, path, _h, _l in _PROFILE_FIELDS}

_VAULT_ASK_PROMPTS: dict[str, str] = {
    "next": "What should I work on next based on my current goals?",
    "health": "Run a health check on my vault and report orphan notes, stale goals, neglected gear.",
    "goals": "Show me my current active goals.",
    "reminders": "What are my current time-bound reminders?",
    "tasks": "Show the ops/queue/ task queue. List pending items by status.",
    "plugin_help": "List all available Sentinel 2nd brain commands grouped by category with one-line descriptions.",
    "plugin_health": "Run full vault diagnostics: orphan notes, dangling wiki links, hub coherence, stale content.",
    "plugin_architect": "Review the current vault structure and provide research-backed advice for evolution.",
    "plugin_recommend": "Analyze the current vault state and provide architecture advice.",
}


@dataclass(frozen=True)
class AccessPolicy:
    """Fail-closed admin authorization policy."""

    admin_ids: frozenset[str] | Literal["*"] = frozenset()

    def is_admin(self, user_id: str) -> bool:
        if self.admin_ids == "*":
            return True
        return bool(self.admin_ids) and user_id in self.admin_ids


def _map_core_error(exc: CoreError) -> Card:
    if isinstance(exc, CoreTimeoutError):
        return Card(
            title="Sentinel Core Timed Out",
            accent="warning",
            blocks=(TextSection("The request took too long to complete. Please try again."),),
            ephemeral=True,
        )
    if isinstance(exc, CoreUnreachableError):
        return Card(
            title="Sentinel Core Unreachable",
            accent="danger",
            blocks=(TextSection("Cannot reach Sentinel Core. Check that `sentinel-core` is running."),),
            ephemeral=True,
        )
    if isinstance(exc, CoreHttpError):
        status = exc.status_code
        if status == 401:
            msg = "Authentication mismatch with Sentinel Core (`SENTINEL_API_KEY`)."
        elif status == 403:
            msg = "Permission denied by Sentinel Core."
        elif status == 404:
            msg = f"Not found: {exc.detail}" if exc.detail else "Requested item was not found."
        elif status == 409:
            msg = f"Conflict: {exc.detail}" if exc.detail else "Operation conflicted with current state."
        elif status == 422:
            msg = f"Validation error: {exc.detail}" if exc.detail else "Input could not be processed."
        elif status == 503:
            msg = f"Service unavailable: {exc.detail}" if exc.detail else "Dependent service unavailable."
        else:
            msg = f"Sentinel Core returned HTTP {status}: {exc.detail}"
        return Card(
            title=f"Request Failed ({status})",
            accent="warning" if status in {404, 409, 422} else "danger",
            blocks=(TextSection(msg),),
            ephemeral=True,
        )
    return Card(
        title="Unexpected Core Error",
        accent="danger",
        blocks=(TextSection(str(exc)),),
        ephemeral=True,
    )


def _normalize_session_event(text: str) -> str:
    collapsed = re.sub(r"[\r\n]+", " ", text).strip()
    collapsed = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", collapsed)
    return collapsed[:500]


def _parse_pieces_input(raw: str) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for item in [p.strip() for p in raw.split(",") if p.strip()]:
        if "@" not in item:
            entries.append({"name": item})
            continue
        name_part, _, tempo_part = item.partition("@")
        entry: dict[str, object] = {"name": name_part.strip()}
        if "/" in tempo_part:
            bpm_s, _, target_s = tempo_part.partition("/")
            if bpm_s.strip().isdigit():
                entry["tempo_bpm"] = int(bpm_s.strip())
            if target_s.strip().isdigit():
                entry["target_bpm"] = int(target_s.strip())
        elif tempo_part.strip().isdigit():
            entry["tempo_bpm"] = int(tempo_part.strip())
        entries.append(entry)
    return entries


class SentinelApp:
    """Deep application module handling all Discord commands, modals, cards, and notifications."""

    def __init__(
        self,
        core: CorePort,
        *,
        signing_secret: bytes,
        policy: AccessPolicy | None = None,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self._core = core
        self._signing_secret = signing_secret
        self._policy = policy or AccessPolicy()
        self._clock = clock or (lambda: int(time.time()))
        self._channel_admin = ChannelAdminSurface(
            core,
            policy=self._policy,
            error_mapper=_map_core_error,
        )
        self._router = SurfaceRouter(core, channel_admin=self._channel_admin)

    def _admin_denied(self) -> Card:
        return Card(
            title="Admin Only",
            accent="danger",
            blocks=(TextSection("Set `SENTINEL_ADMIN_USER_IDS` to authorize this command."),),
            ephemeral=True,
        )

    def _deferred(
        self,
        fn: Callable[[], Any],
        *,
        ephemeral: bool = False,
        open_thread_title: str | None = None,
    ) -> Deferred:
        async def _guarded():
            try:
                return await fn()
            except CoreError as exc:
                return _map_core_error(exc)
            except Exception as exc:
                logger.exception("Unhandled error in deferred surface action")
                return Card(
                    title="Command Error",
                    accent="danger",
                    blocks=(TextSection(f"An unexpected error occurred: `{type(exc).__name__}`."),),
                    ephemeral=True,
                )

        return Deferred(work=_guarded, ephemeral=ephemeral, open_thread_title=open_thread_title)

    def invoke_token(
        self,
        ctx: ActorContext,
        raw_token: str,
        submission: Mapping[str, Any] | None = None,
        *,
        files: tuple[UploadedFile, ...] = (),
    ) -> SurfaceResponse:
        token_or_card = self._verify_token(ctx, raw_token)
        if isinstance(token_or_card, Card):
            return token_or_card
        merged: dict[str, Any] = dict(token_or_card.params)
        if submission:
            merged.update(submission)
        return self.invoke(ctx, token_or_card.action_id, merged, files=files)

    async def invoke_token_async(
        self,
        ctx: ActorContext,
        raw_token: str,
        submission: Mapping[str, Any] | None = None,
        *,
        files: tuple[UploadedFile, ...] = (),
    ) -> SurfaceResponse:
        token_or_card = self._verify_token(ctx, raw_token)
        if isinstance(token_or_card, Card):
            return token_or_card
        merged: dict[str, Any] = dict(token_or_card.params)
        if submission:
            merged.update(submission)
        return await self.invoke_async(ctx, token_or_card.action_id, merged, files=files)

    def _verify_token(self, ctx: ActorContext, raw_token: str) -> ActionToken | Card:
        try:
            token = ActionToken.verify(raw_token, self._signing_secret, now=self._clock())
        except TokenExpiredError:
            return Card(
                title="Action Expired",
                accent="warning",
                blocks=(TextSection("This button or form expired. Re-run the command."),),
                ephemeral=True,
            )
        except TokenInvalidError:
            return Card(
                title="Invalid Action",
                accent="warning",
                blocks=(TextSection("Action signature could not be verified. Re-run the command."),),
                ephemeral=True,
            )

        if token.actor_id is not None and token.actor_id != ctx.user_id:
            return Card(
                title="Not Your Action",
                accent="danger",
                blocks=(TextSection("Only the user who triggered this command can use this control."),),
                ephemeral=True,
            )
        return token

    async def invoke_async(
        self,
        ctx: ActorContext,
        action: str,
        params: Mapping[str, Any] | None = None,
        *,
        files: tuple[UploadedFile, ...] = (),
    ) -> SurfaceResponse:
        return await self._router.route_async(
            ctx,
            action,
            lambda: self._invoke_raw(ctx, action, params, files=files),
        )

    def invoke(
        self,
        ctx: ActorContext,
        action: str,
        params: Mapping[str, Any] | None = None,
        *,
        files: tuple[UploadedFile, ...] = (),
    ) -> SurfaceResponse:
        resp = self._invoke_raw(ctx, action, params, files=files)
        if isinstance(resp, Deferred):
            return self._router.wrap_deferred(ctx, action, resp)
        return resp

    def _invoke_raw(
        self,
        ctx: ActorContext,
        action: str,
        params: Mapping[str, Any] | None = None,
        *,
        files: tuple[UploadedFile, ...] = (),
    ) -> SurfaceResponse:
        p = dict(params or {})

        # --- Channel Admin ---
        if action.startswith("channel."):
            return self._channel_admin.handle(ctx, action, p)

        # --- Chat / Context Ask ---
        if action in {"sen.chat", "sen.reply_submit"}:
            return self._handle_sen_chat(ctx, p)
        if action == "sen.reply_open":
            return OpenForm(
                FormSpec(
                    action=ActionToken("sen.reply_submit", actor_id=ctx.user_id),
                    title="Reply to Sentinel",
                    fields=(
                        ModalField(
                            name="prompt",
                            label="Follow-up message",
                            kind="long_text",
                            placeholder="Ask a follow-up question...",
                            required=True,
                        ),
                    ),
                )
            )
        if action == "sen.context_ask_open":
            author = str(p.get("author") or "Discord message")
            snippet = str(p.get("context") or "")[:1500]
            return OpenForm(
                FormSpec(
                    action=ActionToken("sen.context_ask_submit", actor_id=ctx.user_id),
                    title=f"Ask Sentinel about {author}"[:45],
                    fields=(
                        ModalField(
                            name="question",
                            label="Your question",
                            kind="short_text",
                            placeholder="What should Sentinel do with this?",
                            required=True,
                        ),
                        ModalField(
                            name="context",
                            label="Referenced message",
                            kind="long_text",
                            default=snippet,
                            required=False,
                        ),
                    ),
                )
            )
        if action == "sen.context_ask_submit":
            q = str(p.get("question") or "").strip()
            context = str(p.get("context") or "").strip()
            prompt = f"{q}\n\nReferenced message:\n> {context}" if context else q
            return self._handle_sen_chat(ctx, {"prompt": prompt, "private": True})

        # --- Vault: Note & Inbox ---
        if action in {"vault.note", "vault.note_submit"}:
            content = str(p.get("content") or "").strip()
            topic_raw = str(p.get("topic") or "").strip()
            topic = None if not topic_raw or topic_raw == "auto" else topic_raw
            if not content:
                return self._note_modal(ctx, default_content="", default_topic=topic)
            return self._deferred(
                lambda: self._exec_note_classify(content, topic),
                ephemeral=bool(p.get("ephemeral", False)),
            )
        if action == "vault.note_open":
            return self._note_modal(ctx, default_content=str(p.get("content") or "")[:3500])

        if action == "vault.inbox":
            return self._deferred(lambda: self._exec_inbox_list(ctx, update_existing=False))
        if action == "vault.inbox_refresh":
            return self._deferred(lambda: self._exec_inbox_list(ctx, update_existing=True))
        if action == "vault.inbox_discard":
            entry_n = int(p.get("n") or p.get("entry_n") or 0)
            return self._deferred(lambda: self._exec_inbox_discard(ctx, entry_n))
        if action == "vault.inbox_classify":
            entry_n = int(p.get("n") or p.get("entry_n") or 0)
            values = p.get("values")
            topic = str(values[0] if isinstance(values, (list, tuple)) and values else p.get("topic") or "")
            return self._deferred(lambda: self._exec_inbox_classify(ctx, entry_n, topic))

        # --- Vault: Self-profile Onboarding ---
        if action == "vault.onboard":
            return self._deferred(lambda: self._exec_onboard_status(ctx))
        if action == "vault.onboard_open":
            codes = [c for c in str(p.get("u") or "i,m,g,r").split(",") if c in _PROFILE_BY_CODE]
            if not codes:
                codes = ["i", "m", "g", "r"]
            fields = tuple(
                ModalField(
                    name=code,
                    label=label[:45],
                    kind="long_text",
                    description=path,
                    required=False,
                )
                for code in codes[:4]
                for path, _heading, label in [_PROFILE_BY_CODE[code]]
            )
            return OpenForm(
                FormSpec(
                    action=ActionToken("vault.onboard_submit", {"u": ",".join(codes)}, actor_id=ctx.user_id),
                    title="Sentinel 2nd-Brain Profile",
                    fields=fields,
                )
            )
        if action == "vault.onboard_submit":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            return self._deferred(lambda: self._exec_onboard_submit(ctx, p), ephemeral=True)

        # --- Vault: Read & Ask ---
        if action == "vault.stats":
            return self._deferred(self._exec_vault_stats)
        if action == "vault.graph":
            return self._deferred(self._exec_vault_graph)
        if action == "vault.check":
            return self._deferred(self._exec_vault_check)
        if action == "vault.ask":
            return self._handle_vault_ask(ctx, p)

        # --- Vault: Admin Ops ---
        if action == "vault.ops_sweep":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            return self._deferred(
                lambda: self._exec_ops_sweep(
                    ctx,
                    dry_run=bool(p.get("dry_run", True)),
                    force=bool(p.get("force", False)),
                )
            )
        if action == "vault.ops_pipeline":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            mode = str(p.get("mode") or "ralph")
            return self._deferred(lambda: self._exec_ops_pipeline(ctx, mode))
        if action == "vault.ops_migrate":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            return self._deferred(
                lambda: self._exec_ops_migrate(ctx, dry_run=bool(p.get("dry_run", True)))
            )
        if action == "vault.ops_status":
            job = str(p.get("job") or "sweep")
            return self._deferred(lambda: self._exec_ops_status(ctx, job))

        # --- Music ---
        if action == "music.practice":
            instrument = str(p.get("instrument") or "").strip()
            minutes_raw = p.get("minutes")
            if not instrument or minutes_raw is None:
                return OpenForm(
                    FormSpec(
                        action=ActionToken("music.practice_submit", actor_id=ctx.user_id),
                        title="Log Practice Session",
                        fields=(
                            ModalField("instrument", "Instrument", "short_text", placeholder="guitar, piano..."),
                            ModalField("minutes", "Duration (minutes)", "short_text", placeholder="30"),
                            ModalField("pieces", "Pieces (optional)", "short_text", required=False, placeholder="Bach@110/128, Etude"),
                            ModalField(
                                "energy",
                                "Energy (1-5)",
                                "radio",
                                required=False,
                                options=tuple(SelectOptionSpec(str(i), str(i), default=(i == 3)) for i in range(1, 6)),
                            ),
                            ModalField("notes", "Focus / Reflection", "long_text", required=False),
                        ),
                    )
                )
            return self._deferred(lambda: self._exec_music_practice(p))
        if action == "music.practice_submit":
            return self._deferred(lambda: self._exec_music_practice(p))

        if action == "music.lesson":
            topics_raw = str(p.get("topics") or "").strip()
            if not topics_raw:
                return OpenForm(
                    FormSpec(
                        action=ActionToken("music.lesson_submit", actor_id=ctx.user_id),
                        title="Log Music Lesson",
                        fields=(
                            ModalField("topics", "Topics (comma-separated)", "short_text", placeholder="voicings, sight-reading"),
                            ModalField("instructor", "Instructor", "short_text", required=False, default="Self"),
                            ModalField("instrument", "Instrument", "short_text", required=False),
                            ModalField("notes", "Assignments & Notes", "long_text", required=False),
                        ),
                    )
                )
            return self._deferred(lambda: self._exec_music_lesson(p))
        if action == "music.lesson_submit":
            return self._deferred(lambda: self._exec_music_lesson(p))

        if action == "music.idea":
            title = str(p.get("title") or "").strip()
            if not title:
                return OpenForm(
                    FormSpec(
                        action=ActionToken("music.idea_submit", actor_id=ctx.user_id),
                        title="Capture Musical Idea",
                        fields=(
                            ModalField("title", "Idea Title", "short_text", placeholder="Rainy Waltz"),
                            ModalField("key", "Key", "short_text", required=False, placeholder="Dm"),
                            ModalField("bpm", "BPM", "short_text", required=False, placeholder="120"),
                            ModalField("instrument", "Instrument", "short_text", required=False),
                            ModalField("notes", "Chords, Melody & Notes", "long_text", required=False),
                        ),
                    )
                )
            return self._deferred(lambda: self._exec_music_idea(p))
        if action == "music.idea_submit":
            return self._deferred(lambda: self._exec_music_idea(p))

        if action == "music.history":
            return self._deferred(lambda: self._exec_music_history(p))
        if action == "music.stats":
            return self._deferred(self._exec_music_stats)
        if action == "music.status":
            return self._deferred(self._exec_music_status)
        if action == "music.routine_build":
            return self._deferred(lambda: self._exec_music_routine_build(p))
        if action == "music.routine_list":
            return self._deferred(self._exec_music_routine_list)
        if action == "music.routine_feedback":
            return self._deferred(lambda: self._exec_music_routine_feedback(p))
        if action == "music.listens":
            return self._deferred(lambda: self._exec_music_listens(p))
        if action == "music.enrich":
            return self._deferred(lambda: self._exec_music_enrich(p))
        if action == "music.discogs":
            return self._deferred(lambda: self._exec_music_discogs(p))
        if action == "music.want":
            return self._deferred(lambda: self._exec_music_want(p))
        if action == "music.recs":
            return self._deferred(lambda: self._exec_music_recs(p))

        # --- Pathfinder 2e ---
        if action == "pf.harvest":
            return self._deferred(lambda: self._exec_pf_harvest(ctx, str(p.get("monsters") or "")))
        if action == "pf.rule_ask":
            return self._deferred(lambda: self._exec_pf_rule_ask(ctx, str(p.get("question") or "")))
        if action == "pf.rule_show":
            return self._deferred(lambda: self._exec_pf_rule_show(str(p.get("topic") or "")))
        if action == "pf.rule_history":
            return self._deferred(lambda: self._exec_pf_rule_history(int(p.get("count") or 10)))
        if action == "pf.rule_list":
            return self._deferred(self._exec_pf_rule_list)

        if action == "pf.session_start":
            return self._deferred(lambda: self._exec_pf_session_start(ctx, p))
        if action == "pf.session_recap":
            return self._deferred(lambda: self._exec_pf_session_recap(ctx), ephemeral=True)
        if action == "pf.session_log":
            return self._deferred(lambda: self._exec_pf_session_log(ctx, str(p.get("event") or "")))
        if action == "pf.session_undo":
            return self._deferred(lambda: self._exec_pf_session_undo(ctx))
        if action == "pf.session_show":
            return self._deferred(self._exec_pf_session_show)
        if action == "pf.session_end":
            return self._deferred(lambda: self._exec_pf_session_end(ctx, p))

        if action == "pf.npc_show":
            return self._deferred(lambda: self._exec_pf_npc_show(ctx, str(p.get("name") or "")))
        if action == "pf.npc_stat":
            return self._deferred(lambda: self._exec_pf_npc_stat(str(p.get("name") or "")))
        if action == "pf.npc_create":
            return self._deferred(lambda: self._exec_pf_npc_create(ctx, str(p.get("name") or ""), str(p.get("description") or "")))
        if action == "pf.npc_update":
            return self._deferred(lambda: self._exec_pf_npc_update(ctx, str(p.get("name") or ""), str(p.get("correction") or "")))
        if action == "pf.npc_relate":
            return self._deferred(lambda: self._exec_pf_npc_relate(str(p.get("name") or ""), str(p.get("relation") or ""), str(p.get("target") or "")))
        if action == "pf.npc_export":
            return self._deferred(lambda: self._exec_pf_npc_export(str(p.get("name") or ""), str(p.get("format") or "foundry")))
        if action == "pf.npc_say":
            return self._deferred(lambda: self._exec_pf_npc_say(ctx, str(p.get("npcs") or ""), str(p.get("line") or "")))
        if action == "pf.npc_say_open":
            npcs = str(p.get("npcs") or "")
            return OpenForm(
                FormSpec(
                    action=ActionToken("pf.npc_say_submit", {"npcs": npcs}, actor_id=ctx.user_id),
                    title=f"Speak to {npcs}"[:45] or "NPC Dialogue",
                    fields=(
                        ModalField("line", "What do you say?", "long_text", placeholder="Speak in character..."),
                    ),
                )
            )
        if action == "pf.npc_say_submit":
            return self._deferred(lambda: self._exec_pf_npc_say(ctx, str(p.get("npcs") or ""), str(p.get("line") or "")))
        if action == "pf.npc_import":
            if files:
                return self._deferred(lambda: self._exec_pf_npc_import(ctx, files[0]))
            return OpenForm(
                FormSpec(
                    action=ActionToken("pf.npc_import_submit", actor_id=ctx.user_id),
                    title="Import Foundry Actor JSON",
                    fields=(
                        ModalField("actors_file", "Foundry Actor JSON", "file_upload", max_files=1),
                    ),
                )
            )
        if action == "pf.npc_import_submit":
            if not files:
                return Card(title="No File Uploaded", accent="warning", blocks=(TextSection("Attach a JSON file."),), ephemeral=True)
            return self._deferred(lambda: self._exec_pf_npc_import(ctx, files[0]))

        if action == "pf.player_onboard":
            return OpenForm(
                FormSpec(
                    action=ActionToken("pf.player_onboard_submit", actor_id=ctx.user_id),
                    title="PF2e Player Onboarding",
                    fields=(
                        ModalField("character_name", "Character Name", "short_text", placeholder="Valeros"),
                        ModalField("preferred_name", "Preferred Name", "short_text", default=ctx.display_name or ""),
                        ModalField(
                            "style_preset",
                            "Playstyle Preference",
                            "radio",
                            options=tuple(
                                SelectOptionSpec(preset, preset, default=(idx == 0))
                                for idx, preset in enumerate(pathfinder_player_contract.PLAYER_STYLE_PRESETS)
                            ),
                        ),
                    ),
                )
            )
        if action == "pf.player_onboard_submit":
            return self._deferred(lambda: self._exec_pf_player_onboard(ctx, p), ephemeral=True)
        if action == "pf.player_note":
            return self._deferred(lambda: self._exec_pf_player_call(pathfinder_player_contract.note_call(user_id=ctx.user_id, text=str(p.get("text") or "")), "Player note saved"))
        if action == "pf.player_ask":
            return self._deferred(lambda: self._exec_pf_player_call(pathfinder_player_contract.ask_call(user_id=ctx.user_id, text=str(p.get("text") or "")), "Player answer"))
        if action == "pf.player_npc":
            return self._deferred(lambda: self._exec_pf_player_call(pathfinder_player_contract.npc_call(user_id=ctx.user_id, npc_name=str(p.get("npc_name") or ""), note=str(p.get("note") or "")), "NPC note saved"))
        if action == "pf.player_recall":
            return self._deferred(lambda: self._exec_pf_player_call(pathfinder_player_contract.recall_call(user_id=ctx.user_id, query=str(p.get("query") or "")), "Player recall"))
        if action == "pf.player_todo":
            return self._deferred(lambda: self._exec_pf_player_call(pathfinder_player_contract.todo_call(user_id=ctx.user_id, text=str(p.get("text") or "")), "Player todo"))
        if action == "pf.player_style":
            preset = str(p.get("preset") or "").strip() or None
            act: Literal["list", "set"] = "set" if preset else "list"
            return self._deferred(lambda: self._exec_pf_player_call(pathfinder_player_contract.style_call(user_id=ctx.user_id, action=act, preset=preset), "Player style"))

        if action == "pf.admin_ingest":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            return self._deferred(lambda: self._exec_pf_admin_ingest(ctx, p))
        if action == "pf.admin_foundry_import":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            return self._deferred(lambda: self._exec_pf_admin_foundry_import(p))

        if action == "pf.foundry_search":
            return self._deferred(lambda: self._exec_pf_foundry_search(p))

        if action == "pf.foundry_summarize":
            return self._deferred(lambda: self._exec_pf_foundry_summarize(p))

        if action == "pf.stats":
            return self._deferred(lambda: self._exec_pf_stats(p))

        return Card(
            title="Unknown Action",
            accent="warning",
            blocks=(TextSection(f"Unrecognized action `{action}`."),),
            ephemeral=True,
        )

    # --- Chat ---

    def _handle_sen_chat(self, ctx: ActorContext, p: Mapping[str, Any]) -> SurfaceResponse:
        prompt = str(p.get("prompt") or "").strip()
        if not prompt:
            return Card(title="Empty Prompt", accent="warning", blocks=(TextSection("Provide a message for Sentinel."),), ephemeral=True)
        private = bool(p.get("private", False))
        thread_title = None if (private or not ctx.surface.can_create_thread) else prompt[:50]

        async def _run() -> Card:
            channel_id = (ctx.channel_id or ctx.conversation_id) or None
            result = await self._core.chat_with_persona(
                user_id=ctx.user_id,
                content=prompt,
                source="discord",
                channel_id=channel_id,
                workspace_id=ctx.workspace_id,
                thread_id=ctx.thread_id,
            )
            blocks: list[CardBlock] = [TextSection(result.content or "_(empty response)_")]
            needs_reply_btn = private or ctx.surface.is_user_install or not ctx.surface.has_message_content
            if needs_reply_btn:
                blocks.append(
                    ActionRowBlock(
                        buttons=(
                            ActionButton(
                                label="Reply",
                                style="primary",
                                token=ActionToken("sen.reply_open", actor_id=ctx.user_id),
                            ),
                        )
                    )
                )
            return Card(
                blocks=tuple(blocks),
                accent="info",
                ephemeral=private,
                persona_name=result.display_name,
                persona_avatar_url=result.avatar_url,
            )

        return self._deferred(_run, ephemeral=private, open_thread_title=thread_title)

    # --- Vault ---

    def _note_modal(self, ctx: ActorContext, *, default_content: str, default_topic: str | None = None) -> OpenForm:
        topic_options = (
            SelectOptionSpec("Auto-classify", "auto", default=(default_topic is None)),
            *(SelectOptionSpec(t.title(), t, default=(default_topic == t)) for t in NOTE_CLOSED_VOCAB),
        )
        return OpenForm(
            FormSpec(
                action=ActionToken("vault.note_submit", actor_id=ctx.user_id),
                title="Capture Note to Vault",
                fields=(
                    ModalField("content", "Note content", "long_text", default=default_content or None, required=True),
                    ModalField("topic", "Topic", "select", options=topic_options, required=True),
                ),
            )
        )

    async def _exec_note_classify(self, content: str, topic: str | None) -> Card:
        data = await self._core.post("note/classify", {"content": content, "topic": topic})
        act = data.get("action")
        if act == "filed":
            conf = data.get("confidence")
            conf_s = f" ({conf:.2f})" if isinstance(conf, (int, float)) else ""
            msg = f"Filed to `{data.get('path', '?')}`{conf_s}"
            accent: Literal["success", "info", "warning"] = "success"
        elif act == "inboxed":
            msg = "Queued in `inbox/` (low confidence). Run `/vault inbox` to triage."
            accent = "info"
        elif act == "dropped":
            msg = "Dropped as noise."
            accent = "warning"
        else:
            msg = f"Note result: `{data}`"
            accent = "info"
        return Card(title="Note Capture", accent=accent, blocks=(TextSection(msg),))

    async def _exec_inbox_list(self, ctx: ActorContext, *, update_existing: bool) -> Card:
        data = await self._core.get("inbox")
        entries = data.get("entries") or []
        if not entries:
            return Card(
                title="Inbox",
                accent="success",
                blocks=(TextSection("Your inbox is empty."),),
                update_existing=update_existing,
            )
        blocks: list[CardBlock] = []
        shown = entries[:5]
        for entry in shown:
            n = int(entry.get("entry_n", 0))
            topic = entry.get("proposed_topic") or "unsure"
            text = str(entry.get("candidate_text") or "").strip().replace("\n", " ")
            if len(text) > 160:
                text = text[:157] + "..."
            blocks.append(
                TextSection(
                    f"**#{n}** (`{topic}`): {text}",
                    accessory=ActionButton(
                        label="Discard",
                        style="danger",
                        token=ActionToken("vault.inbox_discard", {"n": str(n)}, actor_id=ctx.user_id),
                    ),
                )
            )
        first_n = int(shown[0].get("entry_n", 1))
        blocks.append(
            ActionRowBlock(
                select=ActionSelect(
                    placeholder=f"Classify #{first_n} as...",
                    token=ActionToken("vault.inbox_classify", {"n": str(first_n)}, actor_id=ctx.user_id),
                    options=tuple(SelectOptionSpec(t.title(), t) for t in NOTE_CLOSED_VOCAB),
                )
            )
        )
        blocks.append(
            ActionRowBlock(
                buttons=(
                    ActionButton(
                        label="Refresh",
                        token=ActionToken("vault.inbox_refresh", actor_id=ctx.user_id),
                    ),
                )
            )
        )
        footer = f"Showing {len(shown)} of {len(entries)} pending entries"
        return Card(
            title="Inbox Triage",
            accent="info",
            blocks=tuple(blocks),
            footer=footer,
            update_existing=update_existing,
        )

    async def _exec_inbox_discard(self, ctx: ActorContext, entry_n: int) -> Card:
        await self._core.post("inbox/discard", {"entry_n": entry_n})
        return await self._exec_inbox_list(ctx, update_existing=True)

    async def _exec_inbox_classify(self, ctx: ActorContext, entry_n: int, topic: str) -> Card:
        if topic not in NOTE_CLOSED_VOCAB:
            return Card(
                title="Invalid Topic",
                accent="warning",
                blocks=(TextSection(f"Unknown topic `{topic}`."),),
                ephemeral=True,
            )
        await self._core.post("inbox/classify", {"entry_n": entry_n, "topic": topic})
        return await self._exec_inbox_list(ctx, update_existing=True)

    async def _exec_onboard_status(self, ctx: ActorContext) -> Card:
        data = await self._core.get("self/profile/status")
        unfilled = list(data.get("unfilled") or [])
        if data.get("complete") or not unfilled:
            return Card(
                title="Self-Profile Complete",
                accent="success",
                blocks=(TextSection("All `self/` profile files are filled."),),
            )
        codes = [_CODE_BY_PROFILE[p] for p in unfilled if p in _CODE_BY_PROFILE]
        lines = "\n".join(f"• `{p}`" for p in unfilled)
        return Card(
            title="Self-Profile Onboarding",
            accent="info",
            blocks=(
                TextSection(f"Remaining unfilled files ({len(unfilled)}):\n{lines}"),
                ActionRowBlock(
                    buttons=(
                        ActionButton(
                            label=f"Fill Remaining ({len(unfilled)})",
                            style="primary",
                            token=ActionToken("vault.onboard_open", {"u": ",".join(codes)}, actor_id=ctx.user_id),
                        ),
                    )
                ),
            ),
        )

    async def _exec_onboard_submit(self, ctx: ActorContext, p: Mapping[str, Any]) -> Card:
        codes = [c for c in str(p.get("u") or "i,m,g,r").split(",") if c in _PROFILE_BY_CODE]
        written: list[str] = []
        skipped: list[str] = []
        for code in codes:
            answer = str(p.get(code) or "").strip()
            if not answer:
                continue
            path, heading, _label = _PROFILE_BY_CODE[code]
            try:
                await self._core.post("self/profile", {"user_id": ctx.user_id, "path": path, "content": f"{heading}\n\n{answer}\n"})
                written.append(path)
            except CoreHttpError as exc:
                if exc.status_code == 409:
                    skipped.append(f"{path} (already filled)")
                else:
                    raise
        summary_lines = []
        if written:
            summary_lines.append("Saved: " + ", ".join(f"`{w}`" for w in written))
        if skipped:
            summary_lines.append("Skipped: " + ", ".join(skipped))
        if not summary_lines:
            summary_lines.append("No answers provided.")
        return Card(title="Profile Onboarding Updated", accent="success" if written else "info", blocks=(TextSection("\n".join(summary_lines)),), ephemeral=True)

    async def _exec_vault_stats(self) -> Card:
        data = await self._core.get("vault/stats")
        items = (
            ("Notes", str(data.get("note_count", 0))),
            ("Hubs", str(data.get("hub_count", 0))),
            ("Orphans", str(data.get("orphan_count", 0))),
            ("Avg Notes/Hub", f"{data.get('avg_notes_per_hub', 0):.1f}"),
            ("Link Density", f"{data.get('link_density', 0):.2f}"),
        )
        return Card(title="Vault Stats", accent="info", blocks=(FieldGrid(items),), footer=data.get("caveat"))

    async def _exec_vault_graph(self) -> Card:
        data = await self._core.get("vault/graph")
        orphans = data.get("orphans") or []
        items = (
            ("Notes", str(data.get("note_count", 0))),
            ("Hubs", str(data.get("hub_count", 0))),
            ("Orphans", str(len(orphans))),
            ("Link Density", f"{data.get('link_density', 0):.2f}"),
        )
        blocks: list[CardBlock] = [FieldGrid(items)]
        if orphans:
            preview = "\n".join(f"• `{o}`" for o in orphans[:10])
            blocks.append(TextSection(f"**Sample orphans**\n{preview}"))
        return Card(title="Vault Graph", accent="info", blocks=tuple(blocks), footer=data.get("caveat"))

    async def _exec_vault_check(self) -> Card:
        data = await self._core.get("vault/check")
        note_count = data.get("note_count", 0)
        compliant = data.get("compliant_count", 0)
        failing = [r for r in (data.get("results") or []) if r.get("failures")]
        blocks: list[CardBlock] = [TextSection(f"**{compliant}/{note_count}** notes schema-compliant.")]
        if failing:
            lines = "\n".join(f"• `{e.get('path', '?')}`: {', '.join(e.get('failures', []))}" for e in failing[:10])
            blocks.append(TextSection(lines))
        return Card(title="Vault Compliance Check", accent="success" if not failing else "warning", blocks=tuple(blocks), footer=data.get("caveat"))

    def _handle_vault_ask(self, ctx: ActorContext, p: Mapping[str, Any]) -> SurfaceResponse:
        act = str(p.get("action") or "next")
        target = str(p.get("target") or "").strip()
        if act in _VAULT_ASK_PROMPTS:
            prompt = _VAULT_ASK_PROMPTS[act]
        elif act == "capture":
            prompt = f"Capture this insight to my inbox/ for processing: {target}"
        elif act == "seed":
            prompt = f"Add this raw content to my inbox/ without processing: {target}"
        elif act == "connect":
            prompt = f"Find connections for the note '{target}' and add a wikilink to the appropriate hub MOC."
        elif act == "review":
            prompt = f"Review note quality for '{target}': check claim title, YAML frontmatter, and wikilinks."
        elif act == "learn":
            prompt = f"Research the topic '{target}' and grow my knowledge graph with new permanent notes."
        elif act == "remember":
            prompt = f"Capture this operational observation to ops/observations/: {target}"
        elif act == "revisit":
            prompt = f"Revisit and update the note '{target}' with current understanding."
        elif act == "plugin_ask":
            prompt = f"Answer this question about my 2nd brain methodology: {target}"
        else:
            prompt = target or _VAULT_ASK_PROMPTS["next"]
        return self._handle_sen_chat(ctx, {"prompt": prompt, "private": True})

    async def _exec_ops_sweep(self, ctx: ActorContext, *, dry_run: bool, force: bool) -> Card:
        data = await self._core.post("vault/sweep/start", {"user_id": ctx.user_id, "force_reclassify": force, "dry_run": dry_run})
        return self._ops_status_card(ctx, "sweep", data, update_existing=False)

    async def _exec_ops_pipeline(self, ctx: ActorContext, mode: str) -> Card:
        data = await self._core.post("vault/pipeline/start", {"user_id": ctx.user_id, "mode": mode})
        return self._ops_status_card(ctx, "pipeline", data, update_existing=False)

    async def _exec_ops_migrate(self, ctx: ActorContext, *, dry_run: bool) -> Card:
        data = await self._core.post("vault/migrate/start", {"user_id": ctx.user_id, "dry_run": dry_run})
        return self._ops_status_card(ctx, "migrate", data, update_existing=False)

    async def _exec_ops_status(self, ctx: ActorContext, job: str) -> Card:
        route = {"sweep": "vault/sweep/status", "pipeline": "vault/pipeline/status", "migrate": "vault/migrate/status"}.get(job, "vault/sweep/status")
        data = await self._core.get(route)
        return self._ops_status_card(ctx, job, data, update_existing=True)

    def _ops_status_card(self, ctx: ActorContext, job: str, data: Mapping[str, Any], *, update_existing: bool) -> Card:
        status = str(data.get("status", "unknown"))
        items = tuple((k, str(v)) for k, v in data.items() if k not in {"planned_moves", "ops_moved", "errors"} and v is not None)
        blocks: list[CardBlock] = [FieldGrid(items[:10])]
        if data.get("errors"):
            blocks.append(TextSection("Errors: " + "; ".join(str(e) for e in data["errors"][:5])))
        blocks.append(
            ActionRowBlock(
                buttons=(
                    ActionButton(
                        label="Refresh Status",
                        style="primary",
                        token=ActionToken("vault.ops_status", {"job": job}, actor_id=ctx.user_id),
                    ),
                )
            )
        )
        accent: Literal["info", "success", "warning", "danger"] = (
            "success" if status in {"complete", "dry-run-complete"} else "warning" if status in {"blocked"} else "danger" if status == "error" else "info"
        )
        return Card(title=f"Vault {job.title()} ({status})", accent=accent, blocks=tuple(blocks), update_existing=update_existing)

    # --- Music ---

    async def _exec_music_call(self, call: music_contract.MusicModuleCall) -> dict[str, Any]:
        if call.method == "GET":
            return await self._core.get(call.route)
        return await self._core.post(call.route, call.payload)

    async def _exec_music_practice(self, p: Mapping[str, Any]) -> Card:
        instrument = str(p.get("instrument") or "").strip()
        minutes_raw = str(p.get("minutes") or "").strip()
        if not instrument or not minutes_raw.isdigit() or int(minutes_raw) <= 0:
            return Card(title="Invalid Practice Input", accent="warning", blocks=(TextSection("Instrument and positive integer minutes are required."),), ephemeral=True)
        energy_val = p.get("energy")
        energy = int(energy_val) if energy_val is not None and str(energy_val).isdigit() else None
        pieces = _parse_pieces_input(str(p.get("pieces") or ""))
        call = music_contract.practice_log_call(
            instrument=instrument,
            duration_minutes=int(minutes_raw),
            pieces=pieces,
            energy=energy,
            notes=str(p.get("notes") or "").strip() or None,
        )
        data = await self._exec_music_call(call)
        return Card(
            title="Practice Logged",
            accent="success",
            blocks=(TextSection(f"Logged **{minutes_raw} min** on **{instrument}** (`{data.get('path', 'vault')}`)."),),
        )

    async def _exec_music_lesson(self, p: Mapping[str, Any]) -> Card:
        topics = [t.strip() for t in str(p.get("topics") or "").split(",") if t.strip()]
        if not topics:
            return Card(title="Missing Topics", accent="warning", blocks=(TextSection("Provide at least one lesson topic."),), ephemeral=True)
        call = music_contract.lesson_log_call(
            topics=topics,
            instructor=str(p.get("instructor") or "Self").strip() or "Self",
            instrument=str(p.get("instrument") or "").strip() or None,
            notes=str(p.get("notes") or "").strip() or None,
        )
        data = await self._exec_music_call(call)
        return Card(title="Lesson Logged", accent="success", blocks=(TextSection(f"Logged lesson on {', '.join(topics)} (`{data.get('path', 'vault')}`)."),))

    async def _exec_music_idea(self, p: Mapping[str, Any]) -> Card:
        title = str(p.get("title") or "").strip()
        bpm_raw = str(p.get("bpm") or "").strip()
        bpm = int(bpm_raw) if bpm_raw.isdigit() else None
        call = music_contract.idea_capture_call(
            title=title,
            key=str(p.get("key") or "").strip() or None,
            bpm=bpm,
            instrument=str(p.get("instrument") or "").strip() or None,
            notes=str(p.get("notes") or "").strip() or None,
        )
        data = await self._exec_music_call(call)
        return Card(title="Idea Captured", accent="success", blocks=(TextSection(f"Captured **{title}** (`{data.get('path', 'vault')}`)."),))

    async def _exec_music_history(self, p: Mapping[str, Any]) -> Card:
        piece = str(p.get("piece") or "").strip()
        if piece:
            data = await self._exec_music_call(music_contract.history_piece_call(piece=piece))
        else:
            days = int(p.get("days") or 7)
            data = await self._exec_music_call(music_contract.history_window_call(days=days))
        sessions = data.get("sessions") or data.get("entries") or []
        summary = f"Found **{len(sessions)}** practice entries." if isinstance(sessions, list) else str(data)
        return Card(title="Music Practice History", accent="info", blocks=(TextSection(summary),))

    async def _exec_music_stats(self) -> Card:
        data = await self._exec_music_call(music_contract.history_summary_call())
        items = tuple((k, str(v)) for k, v in list(data.items())[:8])
        return Card(title="Music Stats & Streak", accent="info", blocks=(FieldGrid(items) if items else TextSection(str(data)),))

    async def _exec_music_status(self) -> Card:
        data = await self._exec_music_call(music_contract.healthz_call())
        return Card(title="Music Module Status", accent="success", blocks=(TextSection(f"Status: `{data.get('status', 'ok')}`"),))

    async def _exec_music_routine_build(self, p: Mapping[str, Any]) -> Card:
        focus = [f.strip() for f in str(p.get("focus") or "").split(",") if f.strip()]
        call = music_contract.routine_build_call(
            instrument=str(p.get("instrument") or "guitar"),
            duration_minutes=int(p.get("minutes") or 30),
            skill_level=str(p.get("level") or "intermediate"),
            focus_areas=focus,
        )
        data = await self._exec_music_call(call)
        return Card(title="Practice Routine", accent="info", blocks=(TextSection(str(data.get("markdown") or data)),))

    async def _exec_music_routine_list(self) -> Card:
        data = await self._exec_music_call(music_contract.routine_list_call())
        routines = data.get("routines") or []
        text = "\n".join(f"• `{r.get('slug', r)}`" if isinstance(r, dict) else f"• `{r}`" for r in routines[:15]) or "No saved routines."
        return Card(title="Saved Routines", accent="info", blocks=(TextSection(text),))

    async def _exec_music_routine_feedback(self, p: Mapping[str, Any]) -> Card:
        rating_raw = p.get("rating")
        rating = int(rating_raw) if rating_raw is not None else None
        call = music_contract.routine_feedback_call(
            routine_slug=str(p.get("slug") or ""),
            notes=str(p.get("notes") or ""),
            rating=rating,
        )
        await self._exec_music_call(call)
        return Card(title="Routine Feedback Recorded", accent="success", blocks=(TextSection(f"Recorded feedback for `{p.get('slug')}`."),))

    async def _exec_music_listens(self, p: Mapping[str, Any]) -> Card:
        call = music_contract.listenbrainz_discovery_call(
            count=max(1, min(int(p.get("count") or 10), 100)),
            username=str(p["username"]).strip() if p.get("username") else None,
        )
        data = await self._exec_music_call(call)
        return Card(
            title="ListenBrainz Discovery",
            accent="info",
            blocks=(TextSection(music_dispatch._format_listens(data, call)),),
        )

    async def _exec_music_enrich(self, p: Mapping[str, Any]) -> Card:
        call = music_contract.listenbrainz_enrich_call(
            note_path=str(p.get("note_path") or "").strip(),
            count=max(1, min(int(p.get("count") or 5), 100)),
            username=str(p["username"]).strip() if p.get("username") else None,
        )
        data = await self._exec_music_call(call)
        return Card(
            title="ListenBrainz Note Enriched",
            accent="success",
            blocks=(TextSection(music_dispatch._format_enrich(data, call)),),
        )

    async def _exec_music_discogs(self, p: Mapping[str, Any]) -> Card:
        release_raw = p.get("release")
        call = music_contract.discogs_discovery_call(
            query=str(p["query"]).strip() if p.get("query") else None,
            release_id=int(release_raw) if release_raw is not None else None,
            limit=max(1, min(int(p.get("limit") or 10), 100)),
            username=str(p["username"]).strip() if p.get("username") else None,
        )
        data = await self._exec_music_call(call)
        return Card(
            title="Discogs Discovery",
            accent="info",
            blocks=(TextSection(music_dispatch._format_discogs(data, call)),),
        )

    async def _exec_music_want(self, p: Mapping[str, Any]) -> Card:
        raw_idea = str(p.get("idea") or "").strip()
        note_path = music_dispatch._resolve_idea_note_path(raw_idea) if raw_idea else None
        rating_raw = p.get("rating")
        call = music_contract.discogs_wantlist_call(
            release_id=int(p.get("release_id") or 0),
            notes=str(p["notes"]).strip() if p.get("notes") else None,
            rating=int(rating_raw) if rating_raw is not None else None,
            note_path=note_path,
        )
        data = await self._exec_music_call(call)
        return Card(
            title="Discogs Wantlist Updated",
            accent="success",
            blocks=(TextSection(music_dispatch._format_want(data, call)),),
        )

    async def _exec_music_recs(self, p: Mapping[str, Any]) -> Card:
        call = music_contract.paired_recommendations_call(
            count=max(1, min(int(p.get("count") or 10), 100)),
            limit=max(1, min(int(p.get("limit") or 10), 100)),
        )
        data = await self._exec_music_call(call)
        return Card(
            title="Paired Music Recommendations",
            accent="info",
            blocks=(TextSection(music_dispatch._format_recs(data, call)),),
        )

    # --- Pathfinder 2e ---

    async def _exec_pf_harvest(self, ctx: ActorContext, monsters_raw: str) -> Card:
        names = [n.strip() for n in monsters_raw.split(",") if n.strip()]
        call = pathfinder_harvest_contract.harvest_call(names=names, user_id=ctx.user_id)
        data = await self._core.post(call.route, call.payload)
        aggregated = data.get("aggregated") or []
        blocks: list[CardBlock] = []
        for comp in aggregated[:6]:
            craft = ", ".join(c.get("name", "?") for c in (comp.get("craftable") or []))
            blocks.append(TextSection(f"**{comp.get('type', '?')}** (Medicine DC {comp.get('medicine_dc', '?')})\nCraftable: {craft or '—'}"))
        return Card(
            title=f"Harvest Report ({len(names)} monster{'s' if len(names) != 1 else ''})",
            accent="success",
            blocks=tuple(blocks) or (TextSection("No harvestable components found."),),
            footer=data.get("footer") or None,
        )

    async def _exec_pf_rule_ask(self, ctx: ActorContext, question: str) -> Card:
        call = pathfinder_rule_contract.query_call(user_id=ctx.user_id, query=question)
        data = await self._core.post(call.route, call.payload)
        marker = data.get("marker", "generated")
        accent: Literal["success", "gold", "danger"] = {"source": "success", "declined": "danger"}.get(marker, "gold")
        parts: list[str] = []
        if marker == "generated":
            parts.append("⚠ **[GENERATED — verify]**")
        if data.get("answer"):
            parts.append(str(data["answer"]))
        if data.get("why"):
            parts.append(f"**Why:** {data['why']}")
        cites = data.get("citations") or []
        if cites:
            cite_lines = "\n".join(f"• {c.get('book', '?')} {('p. ' + str(c['page'])) if c.get('page') else ''} — {c.get('section', '?')}" for c in cites[:3])
            parts.append(f"**Citations**\n{cite_lines}")
        return Card(
            title=str(data.get("question") or question)[:200],
            accent=accent,
            blocks=(TextSection("\n\n".join(parts) or "_(no ruling)_"),),
            footer=f"topic: {data.get('topic', '?')} | ORC license (Paizo) — Foundry pf2e",
        )

    async def _exec_pf_rule_show(self, topic: str) -> Card:
        call = pathfinder_rule_contract.show_call(topic=topic)
        data = await self._core.post(call.route, call.payload)
        return Card(title=f"Rule: {topic}", accent="info", blocks=(TextSection(str(data.get("content") or data)),))

    async def _exec_pf_rule_history(self, n: int) -> Card:
        call = pathfinder_rule_contract.history_call(n=n)
        data = await self._core.post(call.route, call.payload)
        items = data.get("history") or data.get("entries") or []
        text = "\n".join(f"• {it.get('question', it)}" if isinstance(it, dict) else f"• {it}" for it in items[:15]) or "No ruling history."
        return Card(title="Recent Rulings", accent="info", blocks=(TextSection(text),))

    async def _exec_pf_rule_list(self) -> Card:
        call = pathfinder_rule_contract.list_call()
        data = await self._core.post(call.route, call.payload)
        topics = data.get("topics") or []
        text = ", ".join(f"`{t}`" for t in topics[:40]) or "No rule topics indexed."
        return Card(title="Indexed Rule Topics", accent="info", blocks=(TextSection(text),))

    async def _exec_pf_session_start(self, ctx: ActorContext, p: Mapping[str, Any]) -> Card:
        call = pathfinder_session_contract.start_call(
            args=str(p.get("note") or ""),
            force=bool(p.get("force", False)),
            recap=bool(p.get("recap", False)),
            user_id=ctx.user_id,
        )
        data = await self._core.post(call.route, call.payload)
        blocks: list[CardBlock] = [TextSection(f"Note: `{data.get('path', '?')}`")]
        if data.get("recap_text"):
            blocks.append(TextSection(str(data["recap_text"])[:2000]))
        elif data.get("recap_available"):
            blocks.append(
                ActionRowBlock(
                    buttons=(
                        ActionButton(
                            label="Recap last session",
                            style="primary",
                            token=ActionToken("pf.session_recap", actor_id=ctx.user_id),
                        ),
                    )
                )
            )
        return Card(title=f"Session started — {data.get('date', '?')}", accent="success", blocks=tuple(blocks))

    async def _exec_pf_session_recap(self, ctx: ActorContext) -> Card:
        call = pathfinder_session_contract.start_call(recap=True, user_id=ctx.user_id)
        data = await self._core.post(call.route, call.payload)
        recap = str(data.get("recap_text") or data.get("narrative") or "No recap available.")
        return Card(title="Last Session Recap", accent="info", blocks=(TextSection(recap),), ephemeral=True)

    async def _exec_pf_session_log(self, ctx: ActorContext, event: str) -> Card:
        clean = _normalize_session_event(event)
        if not clean:
            return Card(title="Empty Event", accent="warning", blocks=(TextSection("Event text cannot be empty."),), ephemeral=True)
        data = await self._core.post("modules/pathfinder/session", {"verb": "log", "args": clean, "user_id": ctx.user_id})
        return Card(title="Event Logged", accent="info", blocks=(TextSection(f"`{data.get('line', clean)}`"),))

    async def _exec_pf_session_undo(self, ctx: ActorContext) -> Card:
        data = await self._core.post("modules/pathfinder/session", {"verb": "undo", "args": "", "user_id": ctx.user_id})
        return Card(title="Event Removed", accent="warning", blocks=(TextSection(f"Removed: `{data.get('removed', '?')}`\nRemaining: {data.get('remaining', '?')}"),))

    async def _exec_pf_session_show(self) -> Card:
        call = pathfinder_session_contract.show_call()
        data = await self._core.post(call.route, call.payload)
        return Card(title=f"Story so far — {data.get('date', '?')}", accent="info", blocks=(TextSection(str(data.get("narrative") or "_No narrative generated._")),))

    async def _exec_pf_session_end(self, ctx: ActorContext, p: Mapping[str, Any]) -> Card:
        call = pathfinder_session_contract.end_call(args=str(p.get("note") or ""), force=bool(p.get("force", False)), user_id=ctx.user_id)
        data = await self._core.post(call.route, call.payload)
        return Card(title=f"Session ended — {data.get('date', '?')}", accent="success", blocks=(TextSection(str(data.get("recap") or "_Recap empty._")),))

    async def _exec_pf_npc_show(self, ctx: ActorContext, name: str) -> Card:
        call = pathfinder_npc_contract.show_call(name=name, user_id=ctx.user_id)
        data = await self._core.post(call.route, call.payload)
        return Card(title=f"NPC: {name}", accent="gold", blocks=(TextSection(str(data.get("summary") or data.get("content") or data)),))

    async def _exec_pf_npc_stat(self, name: str) -> Card:
        call = pathfinder_npc_contract.stat_call(name=name)
        data = await self._core.post(call.route, call.payload)
        fields = data.get("fields") or {}
        stats = data.get("stats") or {}
        grid = FieldGrid(
            (
                ("AC", str(stats.get("ac", "—"))),
                ("HP", str(stats.get("hp", "—"))),
                ("Fort / Ref / Will", f"{stats.get('fortitude', '—')} / {stats.get('reflex', '—')} / {stats.get('will', '—')}"),
                ("Speed", f"{stats.get('speed', '—')} ft."),
            )
        )
        title = f"{fields.get('name', name)} (Lv {fields.get('level', '?')} {fields.get('ancestry', '')} {fields.get('class', '')})".strip()
        blocks: list[CardBlock] = [grid]
        if fields.get("personality"):
            blocks.insert(0, TextSection(str(fields["personality"])))
        return Card(title=title, accent="gold", blocks=tuple(blocks), footer=f"Mood: {fields.get('mood', 'neutral')}")

    async def _exec_pf_npc_create(self, ctx: ActorContext, name: str, description: str) -> Card:
        call = pathfinder_npc_contract.create_call(name=name, description=description, user_id=ctx.user_id)
        data = await self._core.post(call.route, call.payload)
        return Card(title=f"Created NPC: {name}", accent="success", blocks=(TextSection(f"Saved at `{data.get('path', name)}`."),))

    async def _exec_pf_npc_update(self, ctx: ActorContext, name: str, correction: str) -> Card:
        call = pathfinder_npc_contract.update_call(name=name, correction=correction, user_id=ctx.user_id)
        await self._core.post(call.route, call.payload)
        return Card(title=f"Updated NPC: {name}", accent="success", blocks=(TextSection("Applied correction."),))

    async def _exec_pf_npc_relate(self, name: str, relation: str, target: str) -> Card:
        if relation not in VALID_RELATIONS:
            return Card(title="Invalid Relation", accent="warning", blocks=(TextSection(f"Valid relations: {', '.join(sorted(VALID_RELATIONS))}"),), ephemeral=True)
        call = pathfinder_npc_contract.relate_call(name=name, relation=relation, target=target)
        await self._core.post(call.route, call.payload)
        return Card(title="Relation Recorded", accent="success", blocks=(TextSection(f"`{name}` **{relation}** `{target}`"),))

    async def _exec_pf_npc_export(self, name: str, fmt: str) -> FilePayload:
        if fmt == "pdf":
            call = pathfinder_npc_contract.pdf_call(name=name)
            data = await self._core.post(call.route, call.payload)
            raw = base64.b64decode(data["pdf_b64"])
            return FilePayload(filename=data.get("filename", f"{name}.pdf"), data=raw)
        if fmt == "token":
            call = pathfinder_npc_contract.token_call(name=name)
            data = await self._core.post(call.route, call.payload)
            raw = base64.b64decode(data["png_b64"])
            return FilePayload(filename=data.get("filename", f"{name}.png"), data=raw)
        call = pathfinder_npc_contract.export_foundry_call(name=name)
        data = await self._core.post(call.route, call.payload)
        import json as _json

        return FilePayload(filename=f"{name}.foundry.json", data=_json.dumps(data, indent=2).encode("utf-8"))

    async def _exec_pf_npc_say(self, ctx: ActorContext, npcs_raw: str, line: str) -> Card:
        names = [n.strip() for n in npcs_raw.split(",") if n.strip()]
        call = pathfinder_npc_contract.say_call(names=names, party_line=line, user_id=ctx.user_id, history=[])
        data = await self._core.post(call.route, call.payload)
        replies = data.get("replies") or []
        quote_lines = "\n".join(f"> {r.get('reply', '')}" for r in replies) or "_(no reply generated)_"
        blocks: list[CardBlock] = [TextSection(quote_lines)]
        npcs_joined = ",".join(names)
        if len(npcs_joined) <= 40:
            blocks.append(
                ActionRowBlock(
                    buttons=(
                        ActionButton(
                            label="Reply in Scene",
                            style="primary",
                            token=ActionToken("pf.npc_say_open", {"npcs": npcs_joined}, actor_id=ctx.user_id),
                        ),
                    )
                )
            )
        return Card(title=f"Scene: {', '.join(names)}", accent="gold", blocks=tuple(blocks))

    async def _exec_pf_npc_import(self, ctx: ActorContext, file_obj: UploadedFile) -> Card:
        actors_json = file_obj.data.decode("utf-8")
        call = pathfinder_npc_contract.import_call(actors_json=actors_json, user_id=ctx.user_id)
        data = await self._core.post(call.route, call.payload)
        return Card(title="NPC Imported", accent="success", blocks=(TextSection(f"Imported `{data.get('name', file_obj.filename)}`."),))

    async def _exec_pf_player_onboard(self, ctx: ActorContext, p: Mapping[str, Any]) -> Card:
        call = pathfinder_player_contract.onboard_call(
            user_id=ctx.user_id,
            character_name=str(p.get("character_name") or "").strip(),
            preferred_name=str(p.get("preferred_name") or ctx.display_name or "").strip(),
            style_preset=str(p.get("style_preset") or pathfinder_player_contract.PLAYER_STYLE_PRESETS[0]),
        )
        data = await self._core.post(call.route, call.payload)
        return Card(title="Player Onboarded", accent="success", blocks=(TextSection(f"Profile ready for **{data.get('character_name', p.get('character_name'))}**."),), ephemeral=True)

    async def _exec_pf_player_call(self, call: Any, title: str) -> Card:
        data = await self._core.post(call.route, call.payload)
        msg = data.get("reply") or data.get("answer") or data.get("message") or str(data)
        return Card(title=title, accent="info", blocks=(TextSection(str(msg)),))

    async def _exec_pf_admin_ingest(self, ctx: ActorContext, p: Mapping[str, Any]) -> Card:
        call = pathfinder_ingest_contract.ingest_call(
            archive_root="",
            subfolder=str(p.get("subfolder") or "archive/cartosia"),
            dry_run=bool(p.get("dry_run", True)),
            limit=int(p["limit"]) if p.get("limit") is not None else None,
            force=bool(p.get("force", False)),
            user_id=ctx.user_id,
        )
        data = await self._core.post(call.route, call.payload)
        return Card(title="Pathfinder Ingest", accent="info", blocks=(TextSection(str(data)),))

    async def _exec_pf_admin_foundry_import(self, p: Mapping[str, Any]) -> Card:
        call = pathfinder_foundry_contract.import_messages_call(
            inbox_dir=str(p.get("inbox_dir") or ""),
            dry_run=bool(p.get("dry_run", True)),
            limit=int(p["limit"]) if p.get("limit") is not None else None,
        )
        data = await self._core.post(call.route, call.payload)
        return Card(title="Foundry Message Import", accent="info", blocks=(TextSection(str(data)),))

    async def _exec_pf_foundry_search(self, p: Mapping[str, Any]) -> Card:
        query = str(p.get("query") or "").strip()
        call = pathfinder_foundry_contract.search_foundry_call(
            query=query,
            date_from=p.get("date_from") or None,
            date_to=p.get("date_to") or None,
            limit=int(p.get("limit") or 10),
        )
        data = await self._core.post(call.route, call.payload)
        results = data.get("results") or []
        total = int(data.get("total_matches") or len(results))
        if not results:
            return Card(
                title=f"Foundry Search: {query or '(all)'}",
                accent="info",
                blocks=(TextSection("No matching Foundry chat messages found."),),
            )
        lines: list[str] = [f"Found **{total}** matching note(s):"]
        for hit in results[:5]:
            date_label = hit.get("date") or "?"
            snippet = str(hit.get("snippet") or "").strip()
            if len(snippet) > 220:
                snippet = snippet[:217] + "..."
            lines.append(f"- **[{date_label}]** ({hit.get('match_count', 1)} matches): {snippet}")
        return Card(
            title=f"Foundry Search: {query or '(all)'}",
            accent="info",
            blocks=(TextSection("\n".join(lines)),),
        )

    async def _exec_pf_foundry_summarize(self, p: Mapping[str, Any]) -> Card:
        query = str(p.get("query") or "").strip()
        call = pathfinder_foundry_contract.summarize_foundry_call(
            query=query,
            date_from=p.get("date_from") or None,
            date_to=p.get("date_to") or None,
            limit=int(p.get("limit") or 20),
        )
        data = await self._core.post(call.route, call.payload)
        summary_text = str(data.get("summary_text") or "").strip()
        speakers = data.get("speakers") or []
        highlights = data.get("highlights") or []
        total_rows = int(data.get("total_rows") or 0)
        if not total_rows and not summary_text and not highlights:
            return Card(
                title="Foundry Chat Summary",
                accent="info",
                blocks=(TextSection("No matching Foundry chat messages found to summarize."),),
            )
        parts: list[str] = []
        if summary_text:
            parts.append(summary_text)
        if speakers:
            top_speakers = ", ".join(f"{s.get('speaker', '?')} ({s.get('count', 0)})" for s in speakers[:8])
            parts.append(f"**Top speakers:** {top_speakers}")
        if highlights:
            hl_lines = [
                f"- **{h.get('speaker', '?')}**: {str(h.get('content') or '')[:160]}"
                for h in highlights[:5]
            ]
            parts.append("**Highlights:**\n" + "\n".join(hl_lines))
        return Card(
            title=f"Foundry Chat Summary{f': {query}' if query else ''}",
            accent="info",
            blocks=(TextSection("\n\n".join(parts)),),
        )

    async def _exec_pf_stats(self, p: Mapping[str, Any]) -> Card:
        player = str(p.get("player") or "").strip() or None
        bard = bool(p.get("bard", False))
        call = pathfinder_foundry_contract.stats_foundry_call(
            player=player,
            narrative=bard,
        )
        data = await self._core.post(call.route, call.payload)
        formatted = pathfinder_foundry_adapter.format_foundry_stats(data)
        title = "Bard's Tally" if bard else (f"Stats: {player}" if player else "Campaign Stats")
        return Card(
            title=title,
            accent="info",
            blocks=(TextSection(formatted),),
        )

    # --- Push notifications & startup nudge ---

    def render_notification(self, event: Mapping[str, Any]) -> Card | None:
        event_type = event.get("event_type", "roll")
        if event_type == "chat":
            actor = event.get("actor_name", "DM")
            content = str(event.get("content") or "")[:3500]
            return Card(title=f"[Chat] {actor}", accent="info", blocks=(TextSection(content),))
        if event_type != "roll":
            return None

        outcome = str(event.get("outcome", ""))
        actor = str(event.get("actor_name", "?"))
        target = event.get("target_name")
        emoji = {"criticalSuccess": "🎯", "success": "✅", "failure": "❌", "criticalFailure": "💀"}.get(outcome, "🎲")
        label = {"criticalSuccess": "Critical Hit!", "success": "Success", "failure": "Failure", "criticalFailure": "Critical Failure!"}.get(outcome, outcome.capitalize() or "Roll")
        accent: Literal["gold", "success", "warning", "danger", "info"] = {
            "criticalSuccess": "gold",
            "success": "success",
            "failure": "warning",
            "criticalFailure": "danger",
        }.get(outcome, "info")
        title = f"{emoji} {label} | {actor} vs {target}" if target else f"{emoji} {label} | {actor} ({event.get('roll_type', 'check')})"
        dc_str = "DC: [hidden]" if event.get("dc_hidden") else f"DC/AC: {event.get('dc')}"
        footer_parts = [f"Roll: {event.get('roll_total', '?')}", dc_str]
        if event.get("item_name"):
            footer_parts.append(str(event["item_name"]))
        narrative = str(event.get("narrative") or "")[:3500]
        return Card(
            title=title,
            accent=accent,
            blocks=(TextSection(narrative),) if narrative else (),
            footer=" | ".join(footer_parts),
        )

    async def startup_nudge(self) -> Card | None:
        try:
            status = await self._core.get("self/profile/status", timeout=10.0)
        except CoreError:
            return None
        unfilled = list(status.get("unfilled") or [])
        if status.get("complete") or not unfilled:
            return None
        codes = [_CODE_BY_PROFILE[p] for p in unfilled if p in _CODE_BY_PROFILE]
        n = len(unfilled)
        return Card(
            title="Self-Profile Setup Available",
            accent="info",
            blocks=(
                TextSection(f"Your 2nd-brain profile has **{n}** unfilled file{'s' if n != 1 else ''}."),
                ActionRowBlock(
                    buttons=(
                        ActionButton(
                            label="Start Onboarding",
                            style="primary",
                            token=ActionToken("vault.onboard_open", {"u": ",".join(codes)}),
                        ),
                    )
                ),
            ),
        )
