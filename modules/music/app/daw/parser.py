"""Deterministic DAW project metadata parser with path/size guards (DAW-01..02)."""
from __future__ import annotations

import gzip
import io
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_MAX_FILE_BYTES: int = 25 * 1024 * 1024  # 25 MiB
DEFAULT_MAX_XML_BYTES: int = 20 * 1024 * 1024   # 20 MiB uncompressed XML guard
ALLOWED_EXTENSIONS: tuple[str, ...] = (".als", ".json")

_ABLETON_TRACK_TAGS: dict[str, str] = {
    "AudioTrack": "audio",
    "MidiTrack": "midi",
    "GroupTrack": "group",
    "ReturnTrack": "return",
}


class DawParserError(ValueError):
    """Raised when a DAW project file fails validation or parsing."""


@dataclass(frozen=True)
class DawTrack:
    """Normalized track metadata extracted from a DAW project."""

    name: str
    track_type: str
    index: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "track_type": self.track_type,
            "index": self.index,
        }


@dataclass(frozen=True)
class DawProjectMetadata:
    """Normalized DAW project metadata."""

    daw_type: str
    title: str
    bpm: float | None = None
    time_signature: str | None = None
    time_signature_numerator: int | None = None
    time_signature_denominator: int | None = None
    key: str | None = None
    sample_rate: int | None = None
    track_count: int = 0
    tracks: tuple[DawTrack, ...] = ()
    source_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "daw_type": self.daw_type,
            "title": self.title,
            "bpm": self.bpm,
            "time_signature": self.time_signature,
            "time_signature_numerator": self.time_signature_numerator,
            "time_signature_denominator": self.time_signature_denominator,
            "key": self.key,
            "sample_rate": self.sample_rate,
            "track_count": self.track_count,
            "tracks": [t.to_dict() for t in self.tracks],
            "source_path": self.source_path,
        }


def validate_project_path(
    path: str | Path,
    *,
    base_dir: str | Path | None = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    allowed_extensions: tuple[str, ...] = ALLOWED_EXTENSIONS,
) -> Path:
    """Validate that a DAW project path is safe, bounded, and readable."""
    if max_file_bytes <= 0:
        raise DawParserError("max_file_bytes must be > 0")

    raw_path = Path(path)
    if ".." in raw_path.parts:
        raise DawParserError(f"Path traversal not allowed: {path!r}")

    resolved = raw_path.resolve()
    if base_dir is not None:
        base_resolved = Path(base_dir).resolve()
        if not resolved.is_relative_to(base_resolved):
            raise DawParserError(
                f"Path {resolved} escapes allowed base directory {base_resolved}"
            )

    if resolved.suffix.lower() not in allowed_extensions:
        raise DawParserError(
            f"Unsupported DAW project extension {resolved.suffix!r}; "
            f"expected one of {allowed_extensions}"
        )

    if not resolved.exists() or not resolved.is_file():
        raise DawParserError(f"DAW project file does not exist: {resolved}")

    size = resolved.stat().st_size
    if size > max_file_bytes:
        raise DawParserError(
            f"DAW project file exceeds max size ({size} > {max_file_bytes} bytes)"
        )

    return resolved


def _gunzip_bounded(raw_bytes: bytes, max_xml_bytes: int) -> bytes:
    """Decompress gzipped bytes while guarding against decompression bombs."""
    if not raw_bytes.startswith(b"\x1f\x8b"):
        if len(raw_bytes) > max_xml_bytes:
            raise DawParserError(
                f"XML payload exceeds max size ({len(raw_bytes)} > {max_xml_bytes} bytes)"
            )
        return raw_bytes

    out = bytearray()
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes), mode="rb") as gz:
            while True:
                chunk = gz.read(65536)
                if not chunk:
                    break
                out.extend(chunk)
                if len(out) > max_xml_bytes:
                    raise DawParserError(
                        f"Decompressed .als XML exceeds max size ({max_xml_bytes} bytes)"
                    )
    except (OSError, EOFError) as exc:
        raise DawParserError(f"Invalid gzipped .als payload: {exc}") from exc

    return bytes(out)


def _coerce_float(raw: Any) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val


def _coerce_int(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _extract_als_bpm(root: ET.Element) -> float | None:
    for container_tag in ("MasterTrack", "MainTrack"):
        container = root.find(f".//{container_tag}")
        if container is not None:
            manual = container.find(".//Tempo/Manual")
            if manual is not None and "Value" in manual.attrib:
                bpm = _coerce_float(manual.attrib["Value"])
                if bpm is not None and bpm > 0:
                    return round(bpm, 3)

    manual = root.find(".//Tempo/Manual")
    if manual is not None and "Value" in manual.attrib:
        bpm = _coerce_float(manual.attrib["Value"])
        if bpm is not None and bpm > 0:
            return round(bpm, 3)
    return None


def _extract_als_time_signature(root: ET.Element) -> tuple[int | None, int | None]:
    for tag in ("RemoteableTimeSignature", "TimeSignature"):
        ts_elem = root.find(f".//{tag}")
        if ts_elem is None:
            continue
        num_elem = ts_elem.find("Numerator")
        den_elem = ts_elem.find("Denominator")
        num = _coerce_int(num_elem.attrib.get("Value")) if num_elem is not None else None
        den = _coerce_int(den_elem.attrib.get("Value")) if den_elem is not None else None
        if num and den and num > 0 and den > 0:
            return num, den
    return None, None


def _extract_als_track_name(track_elem: ET.Element, fallback: str) -> str:
    name_elem = track_elem.find("Name")
    if name_elem is not None:
        for child_tag in ("UserName", "EffectiveName", "MemorizedFirstClipName"):
            child = name_elem.find(child_tag)
            if child is not None:
                val = (child.attrib.get("Value") or "").strip()
                if val:
                    return val
    return fallback


def parse_ableton_als_xml(
    xml_text: str,
    *,
    title: str = "Untitled Live Set",
    source_path: str | None = None,
) -> DawProjectMetadata:
    """Parse uncompressed Ableton Live ``.als`` XML text."""
    upper_head = xml_text[:2048].upper()
    if "<!DOCTYPE" in upper_head or "<!ENTITY" in upper_head:
        raise DawParserError("XML DOCTYPE/ENTITY declarations are not permitted")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise DawParserError(f"Malformed Ableton .als XML: {exc}") from exc

    live_set = root.find("LiveSet")
    if live_set is None and root.tag == "LiveSet":
        live_set = root
    if live_set is None:
        raise DawParserError("Missing <LiveSet> element in Ableton .als XML")

    bpm = _extract_als_bpm(live_set)
    ts_num, ts_den = _extract_als_time_signature(live_set)
    time_sig = f"{ts_num}/{ts_den}" if ts_num and ts_den else None

    tracks: list[DawTrack] = []
    tracks_container = live_set.find("Tracks")
    if tracks_container is not None:
        for idx, child in enumerate(tracks_container):
            track_type = _ABLETON_TRACK_TAGS.get(child.tag)
            if track_type is None:
                continue
            name = _extract_als_track_name(child, f"{track_type.title()} {idx + 1}")
            tracks.append(DawTrack(name=name, track_type=track_type, index=len(tracks)))

    return DawProjectMetadata(
        daw_type="ableton",
        title=title,
        bpm=bpm,
        time_signature=time_sig,
        time_signature_numerator=ts_num,
        time_signature_denominator=ts_den,
        track_count=len(tracks),
        tracks=tuple(tracks),
        source_path=source_path,
    )


def parse_ableton_als_bytes(
    raw_bytes: bytes,
    *,
    title: str = "Untitled Live Set",
    source_path: str | None = None,
    max_xml_bytes: int = DEFAULT_MAX_XML_BYTES,
) -> DawProjectMetadata:
    """Parse raw (gzipped or plain) Ableton ``.als`` bytes."""
    xml_bytes = _gunzip_bounded(raw_bytes, max_xml_bytes=max_xml_bytes)
    try:
        xml_text = xml_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DawParserError(f"Unable to decode .als XML as UTF-8: {exc}") from exc
    return parse_ableton_als_xml(xml_text, title=title, source_path=source_path)


def _parse_time_signature_field(
    data: dict[str, Any],
) -> tuple[int | None, int | None]:
    ts = data.get("time_signature") or data.get("TimeSignature")
    if isinstance(ts, str) and "/" in ts:
        parts = ts.split("/", 1)
        num = _coerce_int(parts[0].strip())
        den = _coerce_int(parts[1].strip())
        if num and den and num > 0 and den > 0:
            return num, den
    elif isinstance(ts, dict):
        num = _coerce_int(ts.get("numerator"))
        den = _coerce_int(ts.get("denominator"))
        if num and den and num > 0 and den > 0:
            return num, den

    num = _coerce_int(data.get("TimeSignatureNumerator") or data.get("numerator"))
    den = _coerce_int(data.get("TimeSignatureDenominator") or data.get("denominator"))
    if num and den and num > 0 and den > 0:
        return num, den
    return None, None


def parse_json_project(
    payload: str | bytes | dict[str, Any],
    *,
    default_title: str = "Untitled Project",
    source_path: str | None = None,
) -> DawProjectMetadata:
    """Parse Logic Pro or generic JSON DAW project metadata."""
    if isinstance(payload, (str, bytes)):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise DawParserError(f"Malformed DAW JSON metadata: {exc}") from exc
    elif isinstance(payload, dict):
        data = payload
    else:
        raise DawParserError("JSON project payload must be str, bytes, or dict")

    if not isinstance(data, dict):
        raise DawParserError("DAW JSON root must be an object")

    raw_daw = str(data.get("daw") or data.get("daw_type") or "").strip().lower()
    if raw_daw in ("logic", "logic_pro", "logicpro"):
        daw_type = "logic"
    elif raw_daw == "ableton":
        daw_type = "ableton"
    elif "SongKey" in data or "TimeSignatureNumerator" in data:
        daw_type = "logic"
    else:
        daw_type = raw_daw or "generic"

    title = str(
        data.get("title") or data.get("name") or data.get("ProjectName") or default_title
    ).strip() or default_title

    bpm = _coerce_float(data.get("bpm") or data.get("tempo") or data.get("Tempo"))
    if bpm is not None and bpm <= 0:
        bpm = None
    elif bpm is not None:
        bpm = round(bpm, 3)

    ts_num, ts_den = _parse_time_signature_field(data)
    time_sig = f"{ts_num}/{ts_den}" if ts_num and ts_den else None

    raw_key = data.get("key") or data.get("SongKey")
    key = str(raw_key).strip() if raw_key is not None and str(raw_key).strip() else None

    sample_rate = _coerce_int(data.get("sample_rate") or data.get("SampleRate"))
    if sample_rate is not None and sample_rate <= 0:
        sample_rate = None

    raw_tracks = data.get("tracks") or data.get("Tracks") or []
    tracks: list[DawTrack] = []
    if isinstance(raw_tracks, list):
        for idx, item in enumerate(raw_tracks):
            if isinstance(item, str):
                tracks.append(DawTrack(name=item, track_type="unknown", index=idx))
            elif isinstance(item, dict):
                t_name = str(item.get("name") or f"Track {idx + 1}").strip()
                t_type = str(item.get("type") or item.get("track_type") or "unknown").strip().lower()
                tracks.append(DawTrack(name=t_name, track_type=t_type, index=idx))

    return DawProjectMetadata(
        daw_type=daw_type,
        title=title,
        bpm=bpm,
        time_signature=time_sig,
        time_signature_numerator=ts_num,
        time_signature_denominator=ts_den,
        key=key,
        sample_rate=sample_rate,
        track_count=len(tracks),
        tracks=tuple(tracks),
        source_path=source_path,
    )


def parse_daw_project(
    path: str | Path,
    *,
    base_dir: str | Path | None = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_xml_bytes: int = DEFAULT_MAX_XML_BYTES,
) -> DawProjectMetadata:
    """Safely validate and parse an Ableton ``.als`` or Logic/generic ``.json`` project."""
    resolved = validate_project_path(
        path,
        base_dir=base_dir,
        max_file_bytes=max_file_bytes,
    )
    raw_bytes = resolved.read_bytes()
    title = resolved.stem

    if resolved.suffix.lower() == ".als":
        return parse_ableton_als_bytes(
            raw_bytes,
            title=title,
            source_path=str(resolved),
            max_xml_bytes=max_xml_bytes,
        )

    return parse_json_project(
        raw_bytes,
        default_title=title,
        source_path=str(resolved),
    )
