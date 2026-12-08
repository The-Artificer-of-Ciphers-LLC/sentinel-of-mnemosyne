"""Deterministic DAW project metadata parser (DAW-01..02)."""
from __future__ import annotations

from app.daw.parser import (
    DEFAULT_MAX_FILE_BYTES,
    DEFAULT_MAX_XML_BYTES,
    DawParserError,
    DawProjectMetadata,
    DawTrack,
    parse_ableton_als_bytes,
    parse_ableton_als_xml,
    parse_daw_project,
    parse_json_project,
    validate_project_path,
)

__all__ = [
    "DEFAULT_MAX_FILE_BYTES",
    "DEFAULT_MAX_XML_BYTES",
    "DawParserError",
    "DawProjectMetadata",
    "DawTrack",
    "parse_ableton_als_bytes",
    "parse_ableton_als_xml",
    "parse_daw_project",
    "parse_json_project",
    "validate_project_path",
]
