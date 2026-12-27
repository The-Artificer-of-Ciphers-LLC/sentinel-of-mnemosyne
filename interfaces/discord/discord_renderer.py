"""Thin Discord Components V2 (LayoutView) and Modals V2 compiler + response sender."""

from __future__ import annotations

import io
import logging
import re
from typing import Any, Awaitable, Callable

import discord
from discord import ui

from surface_model import (
    Accent,
    ActionButton,
    ActionRowBlock,
    ActionSelect,
    ButtonStyleKind,
    Card,
    CardBlock,
    Deferred,
    FieldGrid,
    FilePayload,
    FormSpec,
    OpenForm,
    SeparatorBlock,
    SurfaceResponse,
    TextSection,
    UploadedFile,
)
from reply_delivery import ReplyDeliveryPort

logger = logging.getLogger(__name__)

MAX_V2_COMPONENTS = 40
MAX_V2_TEXT_CHARS = 4000
SAFE_TEXT_BUDGET = 3600
MAX_MODAL_FILE_BYTES = 20 * 1024 * 1024

_ACCENT_COLORS: dict[Accent, int] = {
    "neutral": 0x5865F2,
    "info": 0x3498DB,
    "success": 0x2ECC71,
    "warning": 0xF39C12,
    "danger": 0xE74C3C,
    "gold": 0xF1C40F,
}


def _button_style(style: ButtonStyleKind) -> discord.ButtonStyle:
    return {
        "primary": discord.ButtonStyle.primary,
        "secondary": discord.ButtonStyle.secondary,
        "success": discord.ButtonStyle.success,
        "danger": discord.ButtonStyle.danger,
    }.get(style, discord.ButtonStyle.secondary)


def _format_grid(grid: FieldGrid) -> str:
    return "\n".join(f"**{k}:** {v}" for k, v in grid.items)


def _render_card_markdown(card: Card) -> str:
    parts: list[str] = []
    if card.title:
        parts.append(f"# {card.title}")
    for block in card.blocks:
        if isinstance(block, TextSection):
            parts.append(block.markdown)
        elif isinstance(block, FieldGrid):
            parts.append(_format_grid(block))
    if card.footer:
        parts.append(f"---\n{card.footer}")
    return "\n\n".join(parts)


def enforce_card_budget(card: Card) -> tuple[Card, FilePayload | None]:
    """Keep a Card within Discord's 40-component and 4,000-character V2 limits."""
    total_chars = len(card.title or "") + len(card.footer or "")
    for block in card.blocks:
        if isinstance(block, TextSection):
            total_chars += len(block.markdown)
        elif isinstance(block, FieldGrid):
            total_chars += len(_format_grid(block))

    attachment: FilePayload | None = None
    blocks = list(card.blocks)

    if total_chars > SAFE_TEXT_BUDGET:
        full_md = _render_card_markdown(card).encode("utf-8")
        attachment = FilePayload(filename="sentinel-response.md", data=full_md, ephemeral=card.ephemeral)
        new_blocks: list[CardBlock] = []
        remaining = max(400, SAFE_TEXT_BUDGET - len(card.title or "") - len(card.footer or "") - 120)
        for block in blocks:
            if isinstance(block, TextSection):
                if remaining <= 0:
                    continue
                snippet = block.markdown[:remaining]
                if len(block.markdown) > remaining:
                    snippet = snippet.rstrip() + "\n\n…_(truncated; full output attached as `sentinel-response.md`)_"
                remaining -= len(snippet)
                new_blocks.append(TextSection(snippet, accessory=block.accessory))
            else:
                new_blocks.append(block)
        blocks = new_blocks

    # Enforce <= 40 component elements conservatively by capping blocks
    if len(blocks) > 12:
        action_blocks = [b for b in blocks if isinstance(b, ActionRowBlock)]
        content_blocks = [b for b in blocks if not isinstance(b, ActionRowBlock)][:10]
        blocks = content_blocks + action_blocks[:2]

    return (
        Card(
            title=card.title,
            blocks=tuple(blocks),
            accent=card.accent,
            footer=card.footer,
            ephemeral=card.ephemeral,
            update_existing=card.update_existing,
        ),
        attachment,
    )


class SentinelActionButton(ui.DynamicItem[ui.Button], template=r"^(?P<token>v1\|.+)$"):
    """Stateless Components V2 button backed by a signed ActionToken."""

    def __init__(self, token: str, *, label: str, style: discord.ButtonStyle) -> None:
        super().__init__(ui.Button(label=label[:80], style=style, custom_id=token))
        self.token = token

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: ui.Button,
        match: re.Match[str],
        /,
    ) -> "SentinelActionButton":
        return cls(
            match.group("token"),
            label=item.label or "Action",
            style=item.style,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        client = interaction.client
        handler = getattr(client, "handle_surface_token", None)
        if handler is None:
            await interaction.response.send_message("Bot handler unavailable.", ephemeral=True)
            return
        await handler(interaction, self.token, submission=None, files=())


class SentinelActionSelect(ui.DynamicItem[ui.Select], template=r"^(?P<token>v1\|.+)$"):
    """Stateless Components V2 select menu backed by a signed ActionToken."""

    def __init__(
        self,
        token: str,
        *,
        placeholder: str,
        options: list[discord.SelectOption],
        min_values: int = 1,
        max_values: int = 1,
    ) -> None:
        super().__init__(
            ui.Select(
                custom_id=token,
                placeholder=placeholder[:150],
                options=options[:25],
                min_values=min_values,
                max_values=max_values,
            )
        )
        self.token = token

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: ui.Select,
        match: re.Match[str],
        /,
    ) -> "SentinelActionSelect":
        return cls(
            match.group("token"),
            placeholder=item.placeholder or "Select...",
            options=list(item.options),
            min_values=item.min_values,
            max_values=item.max_values,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        client = interaction.client
        handler = getattr(client, "handle_surface_token", None)
        if handler is None:
            await interaction.response.send_message("Bot handler unavailable.", ephemeral=True)
            return
        await handler(interaction, self.token, submission={"values": list(self.item.values)}, files=())


def _build_action_button(spec: ActionButton, signing_secret: bytes) -> SentinelActionButton:
    return SentinelActionButton(
        spec.token.encode(signing_secret),
        label=spec.label,
        style=_button_style(spec.style),
    )


def _build_action_select(spec: ActionSelect, signing_secret: bytes) -> SentinelActionSelect:
    options = [
        discord.SelectOption(
            label=opt.label[:100],
            value=opt.value[:100],
            description=opt.description[:100] if opt.description else None,
            default=opt.default,
        )
        for opt in spec.options[:25]
    ]
    return SentinelActionSelect(
        spec.token.encode(signing_secret),
        placeholder=spec.placeholder,
        options=options,
        min_values=spec.min_values,
        max_values=spec.max_values,
    )


def compile_layout_view(
    card: Card,
    *,
    signing_secret: bytes,
) -> tuple[ui.LayoutView, list[discord.File]]:
    """Compile an immutable Card into a discord.ui.LayoutView (IS_COMPONENTS_V2)."""
    safe_card, overflow_file = enforce_card_budget(card)
    children: list[ui.Item[Any]] = []

    if safe_card.title:
        children.append(ui.TextDisplay(f"### {safe_card.title[:200]}"))

    for block in safe_card.blocks:
        if isinstance(block, TextSection):
            if block.accessory is not None:
                children.append(
                    ui.Section(
                        ui.TextDisplay(block.markdown),
                        accessory=_build_action_button(block.accessory, signing_secret),
                    )
                )
            else:
                children.append(ui.TextDisplay(block.markdown))
        elif isinstance(block, FieldGrid):
            children.append(ui.TextDisplay(_format_grid(block)))
        elif isinstance(block, SeparatorBlock):
            spacing = (
                discord.SeparatorSpacing.large
                if block.large
                else discord.SeparatorSpacing.small
            )
            children.append(ui.Separator(spacing=spacing))
        elif isinstance(block, ActionRowBlock):
            if block.select is not None:
                children.append(ui.ActionRow(_build_action_select(block.select, signing_secret)))
            elif block.buttons:
                children.append(
                    ui.ActionRow(*[_build_action_button(b, signing_secret) for b in block.buttons[:5]])
                )

    if safe_card.footer:
        children.append(ui.TextDisplay(f"-# {safe_card.footer[:250]}"))

    if not children:
        children.append(ui.TextDisplay("_(no content)_"))

    view = ui.LayoutView(timeout=None)
    view.add_item(
        ui.Container(
            *children,
            accent_colour=_ACCENT_COLORS.get(safe_card.accent, 0x5865F2),
        )
    )

    files: list[discord.File] = []
    if overflow_file is not None:
        files.append(
            discord.File(io.BytesIO(overflow_file.data), filename=overflow_file.filename)
        )
    return view, files


ModalSubmitCallback = Callable[
    [discord.Interaction, str, dict[str, Any], tuple[UploadedFile, ...]],
    Awaitable[None],
]


def compile_modal(
    form: FormSpec,
    *,
    signing_secret: bytes,
    on_submit_cb: ModalSubmitCallback,
) -> ui.Modal:
    """Compile a FormSpec into a Modals V2 discord.ui.Modal."""
    raw_token = form.action.encode(signing_secret)
    modal = ui.Modal(title=form.title[:45], custom_id=raw_token)
    field_widgets: list[tuple[str, str, Any]] = []

    for field in form.fields:
        if field.kind in {"short_text", "long_text"}:
            widget: Any = ui.TextInput(
                style=discord.TextStyle.paragraph if field.kind == "long_text" else discord.TextStyle.short,
                placeholder=field.placeholder[:100] if field.placeholder else None,
                default=field.default[:4000] if field.default else None,
                required=field.required,
            )
        elif field.kind == "select":
            widget = ui.Select(
                options=[
                    discord.SelectOption(
                        label=o.label[:100],
                        value=o.value[:100],
                        description=o.description[:100] if o.description else None,
                        default=o.default,
                    )
                    for o in field.options[:25]
                ],
                required=field.required,
                min_values=field.min_values,
                max_values=field.max_values,
            )
        elif field.kind == "radio":
            widget = ui.RadioGroup(
                options=[
                    discord.RadioGroupOption(
                        label=o.label[:100],
                        value=o.value[:100],
                        description=o.description[:100] if o.description else None,
                        default=o.default,
                    )
                    for o in field.options[:10]
                ],
                required=field.required,
            )
        elif field.kind == "checkbox_group":
            widget = ui.CheckboxGroup(
                options=[
                    discord.CheckboxGroupOption(
                        label=o.label[:100],
                        value=o.value[:100],
                        description=o.description[:100] if o.description else None,
                        default=o.default,
                    )
                    for o in field.options[:10]
                ],
                required=field.required,
                min_values=field.min_values,
                max_values=field.max_values,
            )
        elif field.kind == "checkbox":
            widget = ui.Checkbox(default=bool(field.default))
        elif field.kind == "file_upload":
            widget = ui.FileUpload(
                required=field.required,
                min_values=0 if not field.required else 1,
                max_values=field.max_files,
            )
        else:
            raise ValueError(f"Unsupported ModalField kind: {field.kind!r}")

        modal.add_item(
            ui.Label(
                text=field.label[:45],
                description=field.description[:100] if field.description else None,
                component=widget,
            )
        )
        field_widgets.append((field.name, field.kind, widget))

    async def _on_submit(interaction: discord.Interaction) -> None:
        submission: dict[str, Any] = {}
        uploaded: list[UploadedFile] = []
        for name, kind, widget in field_widgets:
            if kind in {"short_text", "long_text"}:
                submission[name] = widget.value
            elif kind == "select":
                vals = list(widget.values or [])
                submission[name] = vals[0] if len(vals) == 1 else vals
            elif kind == "radio":
                submission[name] = widget.value
            elif kind == "checkbox_group":
                submission[name] = list(widget.values or [])
            elif kind == "checkbox":
                submission[name] = bool(widget.value)
            elif kind == "file_upload":
                for att in widget.values or []:
                    if getattr(att, "size", 0) > MAX_MODAL_FILE_BYTES:
                        continue
                    data = await att.read()
                    uploaded.append(
                        UploadedFile(
                            filename=att.filename,
                            content_type=getattr(att, "content_type", None),
                            data=data,
                        )
                    )
        await on_submit_cb(interaction, raw_token, submission, tuple(uploaded))

    modal.on_submit = _on_submit  # type: ignore[method-assign]
    return modal


async def _deliver_final(
    interaction: discord.Interaction,
    final: Card | FilePayload,
    *,
    signing_secret: bytes,
    already_deferred: bool,
    target_thread: Any = None,
    delivery_adapter: ReplyDeliveryPort | None = None,
) -> None:
    if isinstance(final, FilePayload):
        df = discord.File(io.BytesIO(final.data), filename=final.filename)
        if final.caption is not None:
            view, extra_files = compile_layout_view(final.caption, signing_secret=signing_secret)
            all_files = [df, *extra_files]
            if already_deferred:
                await interaction.followup.send(view=view, files=all_files, ephemeral=final.ephemeral)
            else:
                await interaction.response.send_message(view=view, files=all_files, ephemeral=final.ephemeral)
        else:
            if already_deferred:
                await interaction.followup.send(file=df, ephemeral=final.ephemeral)
            else:
                await interaction.response.send_message(file=df, ephemeral=final.ephemeral)
        return

    view, files = compile_layout_view(final, signing_secret=signing_secret)
    if target_thread is not None:
        await target_thread.send(view=view, files=files)
        await interaction.followup.send(f"Response ready in {target_thread.mention}", ephemeral=True)
        return

    if final.update_existing:
        if already_deferred:
            await interaction.edit_original_response(view=view, attachments=files)
        else:
            await interaction.response.edit_message(view=view, attachments=files)
        return

    if (
        already_deferred
        and delivery_adapter is not None
        and not final.ephemeral
        and final.persona_name
        and getattr(interaction, "guild_id", None) is not None
        and getattr(interaction, "channel", None) is not None
    ):
        await delivery_adapter.send_card(
            interaction.channel,
            view,
            files,
            persona_name=final.persona_name,
            persona_avatar_url=final.persona_avatar_url,
        )
        delete_orig = getattr(interaction, "delete_original_response", None)
        if callable(delete_orig):
            try:
                await delete_orig()
            except Exception:
                pass
        return

    if already_deferred:
        await interaction.followup.send(view=view, files=files, ephemeral=final.ephemeral)
    else:
        await interaction.response.send_message(view=view, files=files, ephemeral=final.ephemeral)


async def send_surface_response(
    interaction: discord.Interaction,
    response: SurfaceResponse,
    *,
    signing_secret: bytes,
    on_modal_submit: ModalSubmitCallback,
    on_thread_created: Callable[[int], Awaitable[None]] | None = None,
    already_deferred: bool = False,
    delivery_adapter: ReplyDeliveryPort | None = None,
) -> None:
    """Enforce modal-before-defer ordering and deliver any SurfaceResponse to Discord."""
    if isinstance(response, OpenForm):
        modal = compile_modal(response.form, signing_secret=signing_secret, on_submit_cb=on_modal_submit)
        await interaction.response.send_modal(modal)
        return

    if isinstance(response, Deferred):
        if not already_deferred:
            await interaction.response.defer(thinking=True, ephemeral=response.ephemeral)
            already_deferred = True

        target_thread = None
        if response.open_thread_title and interaction.channel is not None:
            try:
                target_thread = await interaction.channel.create_thread(
                    name=response.open_thread_title[:50] or "Sentinel response",
                    type=discord.ChannelType.public_thread,
                    auto_archive_duration=60,
                )
                if on_thread_created is not None:
                    await on_thread_created(target_thread.id)
            except Exception as exc:
                logger.warning("Could not create thread (falling back to inline followup): %s", exc)
                target_thread = None

        final = await response.work()
        await _deliver_final(
            interaction,
            final,
            signing_secret=signing_secret,
            already_deferred=already_deferred,
            target_thread=target_thread,
            delivery_adapter=delivery_adapter,
        )
        return

    await _deliver_final(
        interaction,
        response,
        signing_secret=signing_secret,
        already_deferred=already_deferred,
        delivery_adapter=delivery_adapter,
    )
