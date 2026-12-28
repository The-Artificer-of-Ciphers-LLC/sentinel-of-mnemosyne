"""Native Discord Slash Groups (4 roots) + Message Context Menus (3) over SentinelApp."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import discord
from discord import app_commands

from surface_model import ActorContext, SurfaceCapabilities, SurfaceResponse, UploadedFile

InteractionDispatcher = Callable[
    [discord.Interaction, str, dict[str, Any], tuple[UploadedFile, ...]],
    Awaitable[None],
]


def _apply_install_scopes(cmd: Any) -> Any:
    allowed_installs = getattr(app_commands, "allowed_installs", None)
    allowed_contexts = getattr(app_commands, "allowed_contexts", None)
    if callable(allowed_installs):
        cmd = allowed_installs(guilds=True, users=True)(cmd)
    if callable(allowed_contexts):
        cmd = allowed_contexts(guilds=True, dms=True, private_channels=True)(cmd)
    return cmd


def build_actor_context(
    interaction: discord.Interaction,
    *,
    has_message_content: bool,
) -> ActorContext:
    """Build ActorContext from a Discord interaction without relying on obfuscated channel names."""
    guild_id = getattr(interaction, "guild_id", None)
    is_dm = guild_id is None
    owners = getattr(interaction, "authorizing_integration_owners", None)
    is_user_install = bool(owners and 0 not in owners and 1 in owners)
    channel = getattr(interaction, "channel", None)
    can_create_thread = bool(
        guild_id is not None
        and not is_user_install
        and channel is not None
        and callable(getattr(channel, "create_thread", None))
    )
    user = interaction.user
    raw_channel_id = str(getattr(interaction, "channel_id", "") or "")
    is_thread = isinstance(channel, discord.Thread) or getattr(channel, "parent_id", None) is not None
    thread_id = raw_channel_id if (is_thread and raw_channel_id) else None
    parent_id = getattr(channel, "parent_id", None)
    effective_channel_id = str(parent_id) if (is_thread and parent_id is not None) else raw_channel_id
    return ActorContext(
        user_id=str(user.id),
        display_name=getattr(user, "display_name", None) or getattr(user, "name", None),
        conversation_id=raw_channel_id,
        surface=SurfaceCapabilities(
            can_create_thread=can_create_thread,
            has_message_content=has_message_content,
            is_dm=is_dm,
            is_user_install=is_user_install,
        ),
        workspace_id=str(guild_id) if guild_id is not None else None,
        channel_id=effective_channel_id,
        thread_id=thread_id,
    )


def register_commands(
    tree: app_commands.CommandTree,
    *,
    dispatch: InteractionDispatcher,
    allowed_channel_ids: set[int] | None = None,
) -> list[str]:
    """Register the 4 slash roots and 3 Message Context Menus on ``tree``."""
    allowlist = allowed_channel_ids or set()
    registered: list[str] = []

    async def _guard_channel(interaction: discord.Interaction) -> bool:
        guild_id = getattr(interaction, "guild_id", None)
        if guild_id is not None and allowlist and interaction.channel_id not in allowlist:
            allowed_mentions = " or ".join(f"<#{cid}>" for cid in allowlist)
            await interaction.response.send_message(
                f"I only respond in {allowed_mentions}. Head there and try again.",
                ephemeral=True,
            )
            return False
        return True

    _raw_dispatch = dispatch

    async def _dispatch_guarded(
        interaction: discord.Interaction,
        action: str,
        params: dict[str, Any],
        files: tuple[UploadedFile, ...] = (),
    ) -> None:
        if not await _guard_channel(interaction):
            return
        await _raw_dispatch(interaction, action, params, files)

    dispatch = _dispatch_guarded  # enforce _guard_channel uniformly across all commands and context menus

    # 1. /sen
    @app_commands.command(name="sen", description="Ask Sentinel a question or start a conversation")
    @app_commands.describe(
        prompt="Your message to Sentinel",
        private="Reply ephemerally (private to you)",
    )
    async def sen_cmd(
        interaction: discord.Interaction,
        prompt: str,
        private: bool = False,
    ) -> None:
        await dispatch(interaction, "sen.chat", {"prompt": prompt, "private": private}, ())

    tree.add_command(_apply_install_scopes(sen_cmd))
    registered.append("sen")

    # 2. /vault
    vault_group = _apply_install_scopes(
        app_commands.Group(name="vault", description="Second-brain Obsidian vault commands")
    )

    @vault_group.command(name="note", description="Capture or classify a note into the vault")
    @app_commands.describe(content="Note text (omit to open form)", topic="Optional topic override")
    async def vault_note(
        interaction: discord.Interaction,
        content: str | None = None,
        topic: str | None = None,
    ) -> None:
        if not await _guard_channel(interaction):
            return
        await dispatch(interaction, "vault.note", {"content": content or "", "topic": topic or ""}, ())

    @vault_group.command(name="inbox", description="Review and triage pending inbox items")
    async def vault_inbox(interaction: discord.Interaction) -> None:
        if not await _guard_channel(interaction):
            return
        await dispatch(interaction, "vault.inbox", {}, ())

    @vault_group.command(name="onboard", description="Check or fill your self/ profile files")
    async def vault_onboard(interaction: discord.Interaction) -> None:
        if not await _guard_channel(interaction):
            return
        await dispatch(interaction, "vault.onboard", {}, ())

    @vault_group.command(name="stats", description="Show vault note, hub, and link metrics")
    async def vault_stats(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "vault.stats", {}, ())

    @vault_group.command(name="graph", description="Show vault graph density and orphan notes")
    async def vault_graph(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "vault.graph", {}, ())

    @vault_group.command(name="check", description="Validate schema compliance across notes/")
    async def vault_check(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "vault.check", {}, ())

    @vault_group.command(name="ask", description="Run a 2nd-brain prompt action (next, health, goals, ...)")
    @app_commands.describe(action="Prompt action name", target="Optional topic, note title, or text")
    async def vault_ask(
        interaction: discord.Interaction,
        action: str = "next",
        target: str = "",
    ) -> None:
        await dispatch(interaction, "vault.ask", {"action": action, "target": target}, ())

    vault_ops = app_commands.Group(name="ops", description="Admin vault background jobs", parent=vault_group)

    @vault_ops.command(name="sweep", description="Start a vault sweep (dry-run by default)")
    async def vault_ops_sweep(
        interaction: discord.Interaction,
        dry_run: bool = True,
        force: bool = False,
    ) -> None:
        await dispatch(interaction, "vault.ops_sweep", {"dry_run": dry_run, "force": force}, ())

    @vault_ops.command(name="pipeline", description="Start the 6 Rs pipeline")
    async def vault_ops_pipeline(
        interaction: discord.Interaction,
        mode: str = "ralph",
    ) -> None:
        await dispatch(interaction, "vault.ops_pipeline", {"mode": mode}, ())

    @vault_ops.command(name="migrate", description="Start flat-7 migration (dry-run by default)")
    async def vault_ops_migrate(
        interaction: discord.Interaction,
        dry_run: bool = True,
    ) -> None:
        await dispatch(interaction, "vault.ops_migrate", {"dry_run": dry_run}, ())

    tree.add_command(vault_group)
    registered.append("vault")

    # 3. /music
    music_group = _apply_install_scopes(
        app_commands.Group(name="music", description="Music practice, lessons, ideas, and routines")
    )

    @music_group.command(name="practice", description="Log a practice session (omit args for form)")
    async def music_practice(
        interaction: discord.Interaction,
        instrument: str | None = None,
        minutes: int | None = None,
        pieces: str = "",
        energy: int | None = None,
        notes: str = "",
    ) -> None:
        await dispatch(
            interaction,
            "music.practice",
            {"instrument": instrument or "", "minutes": minutes, "pieces": pieces, "energy": energy, "notes": notes},
            (),
        )

    @music_group.command(name="lesson", description="Log a music lesson (omit topics for form)")
    async def music_lesson(
        interaction: discord.Interaction,
        topics: str | None = None,
        instructor: str = "Self",
        instrument: str = "",
        notes: str = "",
    ) -> None:
        await dispatch(
            interaction,
            "music.lesson",
            {"topics": topics or "", "instructor": instructor, "instrument": instrument, "notes": notes},
            (),
        )

    @music_group.command(name="idea", description="Capture a musical idea (omit title for form)")
    async def music_idea(
        interaction: discord.Interaction,
        title: str | None = None,
        key: str = "",
        bpm: int | None = None,
        instrument: str = "",
        notes: str = "",
    ) -> None:
        await dispatch(
            interaction,
            "music.idea",
            {"title": title or "", "key": key, "bpm": bpm, "instrument": instrument, "notes": notes},
            (),
        )

    @music_group.command(name="history", description="View practice history by piece or day window")
    async def music_history(
        interaction: discord.Interaction,
        piece: str = "",
        days: int = 7,
    ) -> None:
        await dispatch(interaction, "music.history", {"piece": piece, "days": days}, ())

    @music_group.command(name="stats", description="View practice stats and streaks")
    async def music_stats(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "music.stats", {}, ())

    @music_group.command(name="status", description="Check music module health")
    async def music_status(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "music.status", {}, ())

    music_routine = app_commands.Group(name="routine", description="Practice routines", parent=music_group)

    @music_routine.command(name="build", description="Generate a practice routine")
    async def music_routine_build(
        interaction: discord.Interaction,
        instrument: str,
        minutes: int = 30,
        level: str = "intermediate",
        focus: str = "",
    ) -> None:
        await dispatch(
            interaction,
            "music.routine_build",
            {"instrument": instrument, "minutes": minutes, "level": level, "focus": focus},
            (),
        )

    @music_routine.command(name="list", description="List saved practice routines")
    async def music_routine_list(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "music.routine_list", {}, ())

    @music_routine.command(name="feedback", description="Record feedback on a practice routine")
    async def music_routine_feedback(
        interaction: discord.Interaction,
        slug: str,
        notes: str,
        rating: int | None = None,
    ) -> None:
        await dispatch(
            interaction,
            "music.routine_feedback",
            {"slug": slug, "notes": notes, "rating": rating},
            (),
        )

    @music_group.command(name="listens", description="Show recent ListenBrainz listens and recommendations")
    async def music_listens(
        interaction: discord.Interaction,
        count: int = 10,
        username: str | None = None,
    ) -> None:
        await dispatch(
            interaction,
            "music.listens",
            {"count": count, "username": username},
            (),
        )

    @music_group.command(name="enrich", description="Attach recent ListenBrainz listens to a vault note")
    async def music_enrich(
        interaction: discord.Interaction,
        note_path: str,
        count: int = 5,
        username: str | None = None,
    ) -> None:
        await dispatch(
            interaction,
            "music.enrich",
            {"note_path": note_path, "count": count, "username": username},
            (),
        )

    @music_group.command(name="discogs", description="Search Discogs releases or inspect a release ID")
    async def music_discogs(
        interaction: discord.Interaction,
        query: str | None = None,
        release: int | None = None,
        limit: int = 10,
        username: str | None = None,
    ) -> None:
        await dispatch(
            interaction,
            "music.discogs",
            {"query": query, "release": release, "limit": limit, "username": username},
            (),
        )

    @music_group.command(name="want", description="Add a release to your Discogs wantlist")
    async def music_want(
        interaction: discord.Interaction,
        release_id: int,
        notes: str | None = None,
        idea: str | None = None,
        rating: int | None = None,
    ) -> None:
        await dispatch(
            interaction,
            "music.want",
            {"release_id": release_id, "notes": notes, "idea": idea, "rating": rating},
            (),
        )

    @music_group.command(name="recs", description="Get paired ListenBrainz and Discogs recommendations")
    async def music_recs(
        interaction: discord.Interaction,
        count: int = 10,
        limit: int = 10,
    ) -> None:
        await dispatch(
            interaction,
            "music.recs",
            {"count": count, "limit": limit},
            (),
        )

    tree.add_command(music_group)
    registered.append("music")

    # 4. /pf
    pf_group = _apply_install_scopes(
        app_commands.Group(name="pf", description="Pathfinder 2e GM, NPC, rules, session, and player tools")
    )

    @pf_group.command(name="harvest", description="Compute monster harvest components and crafting DCs")
    async def pf_harvest(interaction: discord.Interaction, monsters: str) -> None:
        await dispatch(interaction, "pf.harvest", {"monsters": monsters}, ())

    pf_npc = app_commands.Group(name="npc", description="NPC lookup, dialogue, stats, and export", parent=pf_group)

    @pf_npc.command(name="show", description="Show an NPC summary")
    async def pf_npc_show(interaction: discord.Interaction, name: str) -> None:
        await dispatch(interaction, "pf.npc_show", {"name": name}, ())

    @pf_npc.command(name="stat", description="Show an NPC stat block")
    async def pf_npc_stat(interaction: discord.Interaction, name: str) -> None:
        await dispatch(interaction, "pf.npc_stat", {"name": name}, ())

    @pf_npc.command(name="say", description="Speak to one or more NPCs in character")
    async def pf_npc_say(interaction: discord.Interaction, npcs: str, line: str) -> None:
        await dispatch(interaction, "pf.npc_say", {"npcs": npcs, "line": line}, ())

    @pf_npc.command(name="create", description="Create a new NPC")
    async def pf_npc_create(interaction: discord.Interaction, name: str, description: str = "") -> None:
        await dispatch(interaction, "pf.npc_create", {"name": name, "description": description}, ())

    @pf_npc.command(name="update", description="Update an NPC with a correction")
    async def pf_npc_update(interaction: discord.Interaction, name: str, correction: str) -> None:
        await dispatch(interaction, "pf.npc_update", {"name": name, "correction": correction}, ())

    @pf_npc.command(name="relate", description="Record a relationship between two NPCs")
    async def pf_npc_relate(interaction: discord.Interaction, name: str, relation: str, target: str) -> None:
        await dispatch(interaction, "pf.npc_relate", {"name": name, "relation": relation, "target": target}, ())

    @pf_npc.command(name="export", description="Export an NPC (foundry, pdf, or token)")
    async def pf_npc_export(interaction: discord.Interaction, name: str, format: str = "foundry") -> None:
        await dispatch(interaction, "pf.npc_export", {"name": name, "format": format}, ())

    @pf_npc.command(name="import", description="Import a Foundry Actor JSON via Modals V2 FileUpload")
    async def pf_npc_import(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "pf.npc_import", {}, ())

    pf_session = app_commands.Group(name="session", description="Session logging and recaps", parent=pf_group)

    @pf_session.command(name="start", description="Start a Pathfinder session")
    async def pf_session_start(
        interaction: discord.Interaction,
        note: str = "",
        force: bool = False,
        recap: bool = False,
    ) -> None:
        await dispatch(interaction, "pf.session_start", {"note": note, "force": force, "recap": recap}, ())

    @pf_session.command(name="log", description="Log an event to the active session")
    async def pf_session_log(interaction: discord.Interaction, event: str) -> None:
        await dispatch(interaction, "pf.session_log", {"event": event}, ())

    @pf_session.command(name="undo", description="Undo the last logged session event")
    async def pf_session_undo(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "pf.session_undo", {}, ())

    @pf_session.command(name="show", description="Show the active session story so far")
    async def pf_session_show(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "pf.session_show", {}, ())

    @pf_session.command(name="end", description="End the active session and generate recap")
    async def pf_session_end(interaction: discord.Interaction, note: str = "", force: bool = False) -> None:
        await dispatch(interaction, "pf.session_end", {"note": note, "force": force}, ())

    pf_rule = app_commands.Group(name="rule", description="PF2e Remaster rules lookup", parent=pf_group)

    @pf_rule.command(name="ask", description="Ask a Pathfinder 2e Remaster rules question")
    async def pf_rule_ask(interaction: discord.Interaction, question: str) -> None:
        await dispatch(interaction, "pf.rule_ask", {"question": question}, ())

    @pf_rule.command(name="show", description="Show a cached rules topic")
    async def pf_rule_show(interaction: discord.Interaction, topic: str) -> None:
        await dispatch(interaction, "pf.rule_show", {"topic": topic}, ())

    @pf_rule.command(name="history", description="Show recent rules rulings")
    async def pf_rule_history(interaction: discord.Interaction, count: int = 10) -> None:
        await dispatch(interaction, "pf.rule_history", {"count": count}, ())

    @pf_rule.command(name="list", description="List indexed rule topics")
    async def pf_rule_list(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "pf.rule_list", {}, ())

    pf_player = app_commands.Group(name="player", description="Player character and campaign tools", parent=pf_group)

    @pf_player.command(name="onboard", description="Open player onboarding form")
    async def pf_player_onboard(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "pf.player_onboard", {}, ())

    @pf_player.command(name="note", description="Save a player note")
    async def pf_player_note(interaction: discord.Interaction, text: str) -> None:
        await dispatch(interaction, "pf.player_note", {"text": text}, ())

    @pf_player.command(name="ask", description="Ask a campaign question as a player")
    async def pf_player_ask(interaction: discord.Interaction, text: str) -> None:
        await dispatch(interaction, "pf.player_ask", {"text": text}, ())

    @pf_player.command(name="npc", description="Add a player note about an NPC")
    async def pf_player_npc(interaction: discord.Interaction, npc_name: str, note: str) -> None:
        await dispatch(interaction, "pf.player_npc", {"npc_name": npc_name, "note": note}, ())

    @pf_player.command(name="recall", description="Recall campaign details")
    async def pf_player_recall(interaction: discord.Interaction, query: str) -> None:
        await dispatch(interaction, "pf.player_recall", {"query": query}, ())

    @pf_player.command(name="todo", description="Add a player todo item")
    async def pf_player_todo(interaction: discord.Interaction, text: str) -> None:
        await dispatch(interaction, "pf.player_todo", {"text": text}, ())

    @pf_player.command(name="style", description="List or set player style preset")
    async def pf_player_style(interaction: discord.Interaction, preset: str = "") -> None:
        await dispatch(interaction, "pf.player_style", {"preset": preset}, ())

    pf_admin = app_commands.Group(name="admin", description="Admin Pathfinder ingestion tools", parent=pf_group)

    @pf_admin.command(name="ingest", description="Ingest campaign archive (dry-run by default)")
    async def pf_admin_ingest(
        interaction: discord.Interaction,
        subfolder: str = "archive/cartosia",
        dry_run: bool = True,
        limit: int | None = None,
        force: bool = False,
    ) -> None:
        await dispatch(
            interaction,
            "pf.admin_ingest",
            {"subfolder": subfolder, "dry_run": dry_run, "limit": limit, "force": force},
            (),
        )

    @pf_admin.command(name="foundry-import", description="Import Foundry chat log archive (dry-run by default)")
    async def pf_admin_foundry_import(
        interaction: discord.Interaction,
        inbox_dir: str,
        dry_run: bool = True,
        limit: int | None = None,
    ) -> None:
        await dispatch(
            interaction,
            "pf.admin_foundry_import",
            {"inbox_dir": inbox_dir, "dry_run": dry_run, "limit": limit},
            (),
        )

    pf_foundry = app_commands.Group(
        name="foundry",
        description="Search and summarize imported Foundry chat logs",
        parent=pf_group,
    )

    @pf_foundry.command(name="search", description="Search imported Foundry chat logs")
    @app_commands.describe(
        query="Search text",
        date_from="Start date (YYYY-MM-DD)",
        date_to="End date (YYYY-MM-DD)",
        limit="Maximum number of matched notes (default 10)",
    )
    async def pf_foundry_search(
        interaction: discord.Interaction,
        query: str,
        date_from: str | None = None,
        date_to: str | None = None,
        limit: int = 10,
    ) -> None:
        await dispatch(
            interaction,
            "pf.foundry_search",
            {"query": query, "date_from": date_from, "date_to": date_to, "limit": limit},
            (),
        )

    @pf_foundry.command(name="summarize", description="Summarize imported Foundry chat logs")
    @app_commands.describe(
        query="Optional search filter",
        date_from="Start date (YYYY-MM-DD)",
        date_to="End date (YYYY-MM-DD)",
        limit="Maximum number of highlights (default 20)",
    )
    async def pf_foundry_summarize(
        interaction: discord.Interaction,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        limit: int = 20,
    ) -> None:
        await dispatch(
            interaction,
            "pf.foundry_summarize",
            {"query": query, "date_from": date_from, "date_to": date_to, "limit": limit},
            (),
        )

    @pf_group.command(name="stats", description="Show Foundry campaign/player stats and Bard's Tally")
    @app_commands.describe(
        player="Optional character/player name",
        bard="Include an in-character Bard's Tally narrative summary",
    )
    async def pf_stats(
        interaction: discord.Interaction,
        player: str = "",
        bard: bool = False,
    ) -> None:
        await dispatch(
            interaction,
            "pf.stats",
            {"player": player, "bard": bard},
            (),
        )

    tree.add_command(pf_group)
    registered.append("pf")

    # 5. /channel
    channel_group = _apply_install_scopes(
        app_commands.Group(name="channel", description="Channel domain and personality binding")
    )

    @channel_group.command(name="bind", description="Bind this channel to a domain and personality")
    async def channel_bind(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "channel.bind_open", {}, ())

    @channel_group.command(name="status", description="Show the current channel domain and personality")
    async def channel_status(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "channel.status", {}, ())

    @channel_group.command(name="unbind", description="Remove this channel's explicit domain binding")
    async def channel_unbind(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "channel.unbind", {}, ())

    @channel_group.command(name="list", description="List bound channels in this server")
    async def channel_list(interaction: discord.Interaction) -> None:
        await dispatch(interaction, "channel.list", {}, ())

    tree.add_command(channel_group)
    registered.append("channel")

    # 6-8. Message Context Menus (zero MESSAGE_CONTENT intent required)
    async def _ctx_capture_to_vault(interaction: discord.Interaction, message: discord.Message) -> None:
        await dispatch(
            interaction,
            "vault.note_open",
            {"content": getattr(message, "content", "") or ""},
            (),
        )

    async def _ctx_ask_sentinel(interaction: discord.Interaction, message: discord.Message) -> None:
        author = getattr(getattr(message, "author", None), "display_name", None) or "Discord"
        await dispatch(
            interaction,
            "sen.context_ask_open",
            {"context": getattr(message, "content", "") or "", "author": author},
            (),
        )

    async def _ctx_log_pf_session(interaction: discord.Interaction, message: discord.Message) -> None:
        await dispatch(
            interaction,
            "pf.session_log",
            {"event": getattr(message, "content", "") or ""},
            (),
        )

    for menu_name, cb in (
        ("Capture to Vault", _ctx_capture_to_vault),
        ("Ask Sentinel", _ctx_ask_sentinel),
        ("Log to PF2e Session", _ctx_log_pf_session),
    ):
        menu = _apply_install_scopes(app_commands.ContextMenu(name=menu_name, callback=cb))
        tree.add_command(menu)
        registered.append(menu_name)

    return registered
