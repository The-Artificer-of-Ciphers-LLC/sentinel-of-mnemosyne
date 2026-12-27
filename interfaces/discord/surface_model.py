"""Discord-free immutable surface model for cards, forms, files, and deferred responses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal

from action_token import ActionToken

Accent = Literal["neutral", "info", "success", "warning", "danger", "gold"]
ButtonStyleKind = Literal["primary", "secondary", "success", "danger"]
ModalFieldKind = Literal[
    "short_text",
    "long_text",
    "select",
    "radio",
    "checkbox_group",
    "checkbox",
    "file_upload",
]


@dataclass(frozen=True)
class SurfaceCapabilities:
    """Capabilities of the Discord surface where an interaction originated."""

    can_create_thread: bool = False
    has_message_content: bool = False
    is_dm: bool = False
    is_user_install: bool = False


@dataclass(frozen=True)
class ActorContext:
    """Caller identity and surface metadata passed into SentinelApp."""

    user_id: str
    display_name: str | None = None
    conversation_id: str = ""
    surface: SurfaceCapabilities = field(default_factory=SurfaceCapabilities)
    workspace_id: str | None = None
    channel_id: str = ""
    thread_id: str | None = None


@dataclass(frozen=True)
class UploadedFile:
    """File attachment normalized from a slash command or Modals V2 FileUpload."""

    filename: str
    content_type: str | None
    data: bytes


@dataclass(frozen=True)
class SelectOptionSpec:
    """Option item for Select, RadioGroup, or CheckboxGroup."""

    label: str
    value: str
    description: str | None = None
    default: bool = False


@dataclass(frozen=True)
class ActionButton:
    """Stateless interactive button backed by a signed ActionToken."""

    label: str
    token: ActionToken
    style: ButtonStyleKind = "secondary"


@dataclass(frozen=True)
class ActionSelect:
    """Stateless select menu backed by a signed ActionToken."""

    placeholder: str
    token: ActionToken
    options: tuple[SelectOptionSpec, ...]
    min_values: int = 1
    max_values: int = 1


@dataclass(frozen=True)
class TextSection:
    """Markdown text block with an optional inline accessory button."""

    markdown: str
    accessory: ActionButton | None = None


@dataclass(frozen=True)
class FieldGrid:
    """Key-value summary rows rendered inside a card."""

    items: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class SeparatorBlock:
    """Visual divider between card sections."""

    large: bool = False


@dataclass(frozen=True)
class ActionRowBlock:
    """Row of action buttons or a single select menu."""

    buttons: tuple[ActionButton, ...] = ()
    select: ActionSelect | None = None


CardBlock = TextSection | FieldGrid | SeparatorBlock | ActionRowBlock


@dataclass(frozen=True)
class Card:
    """Rich structured message rendered to Components V2 LayoutView."""

    title: str | None = None
    blocks: tuple[CardBlock, ...] = ()
    accent: Accent = "neutral"
    footer: str | None = None
    ephemeral: bool = False
    update_existing: bool = False
    persona_name: str | None = None
    persona_avatar_url: str | None = None


@dataclass(frozen=True)
class FilePayload:
    """Binary file response with an optional accompanying Card."""

    filename: str
    data: bytes
    caption: Card | None = None
    ephemeral: bool = False


@dataclass(frozen=True)
class ModalField:
    """One labeled field inside a Modals V2 FormSpec."""

    name: str
    label: str
    kind: ModalFieldKind
    description: str | None = None
    required: bool = True
    default: str | None = None
    placeholder: str | None = None
    options: tuple[SelectOptionSpec, ...] = ()
    min_values: int = 1
    max_values: int = 1
    max_files: int = 1


@dataclass(frozen=True)
class FormSpec:
    """Modals V2 form specification (1..5 top-level Label fields)."""

    action: ActionToken
    title: str
    fields: tuple[ModalField, ...]

    def __post_init__(self) -> None:
        if not 1 <= len(self.fields) <= 5:
            raise ValueError(f"FormSpec requires 1..5 fields (got {len(self.fields)})")


@dataclass(frozen=True)
class OpenForm:
    """Synchronous response instructing Discord to open a Modal before any defer."""

    form: FormSpec


FinalResponse = Card | FilePayload


@dataclass(frozen=True)
class Deferred:
    """Asynchronous work unit run after Discord's 3-second interaction defer."""

    work: Callable[[], Awaitable[FinalResponse]]
    ephemeral: bool = False
    open_thread_title: str | None = None


SurfaceResponse = FinalResponse | OpenForm | Deferred
