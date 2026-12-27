"""DAW project parsing and note-linking routes (DAW-01..02)."""
from __future__ import annotations

import base64
import binascii
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.daw.parser import (
    ALLOWED_EXTENSIONS,
    DawParserError,
    DawProjectMetadata,
    attach_daw_to_note,
    detect_daw_type,
    parse_daw_bytes,
    parse_daw_project,
)
from app.models import (
    IdeaCaptureRequest,
    PieceEntry,
    PracticeLogRequest,
    _validate_iso_date,
)
from app.notes import render_idea_note, render_practice_note, resolve_unique_path
from app.routes import get_obsidian_client, write_vault_note
from app.slugs import slugify

router = APIRouter()


class DawParseRequest(BaseModel):
    """Request payload for POST /daw/parse."""

    file_path: Optional[str] = None
    content_base64: Optional[str] = None
    filename: Optional[str] = None
    daw_type: Optional[str] = None
    create_note_type: Optional[Literal["idea", "practice"]] = None
    instrument: Optional[str] = None
    duration_minutes: int = Field(default=30, gt=0)
    date: Optional[str] = None
    title: Optional[str] = None

    @field_validator("date", mode="before")
    @classmethod
    def _validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_iso_date(v)


class DawParseResponse(BaseModel):
    """Response payload for POST /daw/parse."""

    metadata: dict[str, Any]
    note_path: Optional[str] = None
    note_type: Optional[str] = None


class DawLinkRequest(BaseModel):
    """Request payload for POST /daw/link."""

    note_path: str
    project_path: Optional[str] = None
    file_path: Optional[str] = None
    daw_type: Optional[str] = None
    title: Optional[str] = None
    bpm: Optional[float] = Field(default=None, gt=0)
    content_base64: Optional[str] = None
    filename: Optional[str] = None


class DawLinkResponse(BaseModel):
    """Response payload for POST /daw/link."""

    note_path: str
    daw_type: str
    project: str
    linked: bool = True
    metadata: dict[str, Any]


def _decode_base64_payload(content_base64: str) -> bytes:
    try:
        return base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid base64 DAW payload: {exc}",
        ) from exc


@router.post("/daw/parse", response_model=DawParseResponse)
async def parse_daw_endpoint(
    payload: DawParseRequest,
    request: Request,
) -> DawParseResponse:
    """Parse a DAW project from ``file_path`` or ``content_base64``+``filename``.

    Optionally creates a linked ``idea`` or ``practice`` note in the vault.
    """
    if not payload.file_path and not payload.content_base64:
        raise HTTPException(
            status_code=400,
            detail="Either file_path or content_base64 + filename must be provided",
        )
    if payload.content_base64 and not payload.filename:
        raise HTTPException(
            status_code=400,
            detail="filename is required when content_base64 is provided",
        )

    project_ref: str | None = payload.file_path or payload.filename
    try:
        if payload.file_path:
            meta = parse_daw_project(payload.file_path)
        else:
            raw_bytes = _decode_base64_payload(payload.content_base64 or "")
            meta = parse_daw_bytes(raw_bytes, filename=payload.filename or "")
    except DawParserError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.daw_type or payload.title:
        meta = replace(
            meta,
            daw_type=detect_daw_type(project_ref or "", explicit_daw=payload.daw_type)
            if payload.daw_type
            else meta.daw_type,
            title=payload.title.strip() if payload.title and payload.title.strip() else meta.title,
        )

    note_path: str | None = None
    note_type: str | None = None
    if payload.create_note_type is not None:
        client = get_obsidian_client(request)
        resolved_title = meta.title
        bpm_int = int(round(meta.bpm)) if meta.bpm is not None and meta.bpm >= 1 else None

        if payload.create_note_type == "idea":
            base_slug = slugify(resolved_title)
            note_path, unique_slug = await resolve_unique_path(
                client, "music/ideas", base_slug
            )
            idea_req = IdeaCaptureRequest(
                title=resolved_title,
                key=meta.key,
                bpm=bpm_int,
                time_signature=meta.time_signature or "4/4",
                instrument=payload.instrument,
                notes=f"Captured from {meta.daw_type} project ({meta.track_count} tracks, {meta.plugin_count} plugins).",
            )
            body, _ = render_idea_note(idea_req, unique_slug)
            updated_body = attach_daw_to_note(body, meta, project_ref=project_ref)
            await write_vault_note(client, note_path, updated_body)
            note_type = "idea"
        elif payload.create_note_type == "practice":
            resolved_instrument = (payload.instrument or "DAW").strip()
            date_str = _validate_iso_date(payload.date)
            instrument_slug = slugify(resolved_instrument)
            note_path, _ = await resolve_unique_path(
                client,
                "music/practice-log",
                f"{date_str}-{instrument_slug}",
            )
            practice_req = PracticeLogRequest(
                date=date_str,
                instrument=resolved_instrument,
                duration_minutes=payload.duration_minutes,
                pieces=[PieceEntry(name=resolved_title, bpm=bpm_int)],
                notes=f"DAW session in {meta.daw_type} ({meta.track_count} tracks, {meta.plugin_count} plugins).",
            )
            body, _ = render_practice_note(practice_req, date_str)
            updated_body = attach_daw_to_note(body, meta, project_ref=project_ref)
            await write_vault_note(client, note_path, updated_body)
            note_type = "practice"

    return DawParseResponse(
        metadata=meta.to_dict(),
        note_path=note_path,
        note_type=note_type,
    )


@router.post("/daw/link", response_model=DawLinkResponse)
async def link_daw_to_note_endpoint(
    payload: DawLinkRequest,
    request: Request,
) -> DawLinkResponse:
    """Link a DAW project (parsed file or path reference) to an existing vault note."""
    if ".." in Path(payload.note_path).parts:
        raise HTTPException(status_code=400, detail="Path traversal not allowed in note_path")

    project_ref = payload.project_path or payload.file_path
    if project_ref and ".." in Path(project_ref).parts:
        raise HTTPException(status_code=400, detail="Path traversal not allowed in project_path")

    client = get_obsidian_client(request)
    existing = await client.get_note(payload.note_path)
    if existing is None:
        raise HTTPException(
            status_code=404,
            detail=f"Note not found at {payload.note_path}",
        )

    meta: DawProjectMetadata
    if payload.content_base64:
        if not payload.filename:
            raise HTTPException(
                status_code=400,
                detail="filename is required when content_base64 is provided",
            )
        raw_bytes = _decode_base64_payload(payload.content_base64)
        try:
            meta = parse_daw_bytes(raw_bytes, filename=payload.filename)
        except DawParserError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if payload.daw_type:
            meta = replace(
                meta,
                daw_type=detect_daw_type(payload.filename, explicit_daw=payload.daw_type),
            )
        project_ref = project_ref or payload.filename
    elif project_ref:
        p = Path(project_ref)
        if p.exists() and p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS:
            try:
                meta = parse_daw_project(p)
            except DawParserError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if payload.daw_type:
                meta = replace(
                    meta,
                    daw_type=detect_daw_type(project_ref, explicit_daw=payload.daw_type),
                )
        else:
            detected_daw = detect_daw_type(project_ref, explicit_daw=payload.daw_type)
            meta = DawProjectMetadata(
                daw_type=detected_daw,
                title=payload.title.strip() if payload.title and payload.title.strip() else (p.stem or "Untitled Project"),
                bpm=payload.bpm,
                source_path=project_ref,
            )
    elif payload.daw_type or payload.title:
        detected_daw = detect_daw_type(payload.title or "", explicit_daw=payload.daw_type)
        meta = DawProjectMetadata(
            daw_type=detected_daw,
            title=payload.title.strip() if payload.title and payload.title.strip() else "Untitled Project",
            bpm=payload.bpm,
        )
        project_ref = meta.title
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide project_path, file_path, content_base64+filename, or daw_type",
        )

    updated = attach_daw_to_note(existing, meta, project_ref=project_ref)
    await write_vault_note(client, payload.note_path, updated)
    return DawLinkResponse(
        note_path=payload.note_path,
        daw_type=meta.daw_type,
        project=project_ref or meta.title,
        linked=True,
        metadata=meta.to_dict(),
    )
