"""Pydantic v2 message envelope models."""
from pydantic import BaseModel, Field


class MessageEnvelope(BaseModel):
    """Incoming message from any interface."""
    content: str = Field(..., min_length=1, max_length=32_000)
    user_id: str = Field(
        max_length=64,
        pattern=r"^[a-zA-Z0-9_-]+$",
    )
    source: str | None = None          # Interface identifier (e.g., "discord", "imessage")
    channel_id: str | None = None      # Interface-specific channel identifier
    workspace_id: str | None = None    # Guild / workspace identifier (None for DMs)
    thread_id: str | None = None       # Thread identifier within a channel
    # id, timestamp, attachments, metadata: reserved for future expansion — not currently in use


class ResponseEnvelope(BaseModel):
    """Outgoing AI response."""
    content: str
    model: str
    domain_id: str | None = None
    persona_id: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
