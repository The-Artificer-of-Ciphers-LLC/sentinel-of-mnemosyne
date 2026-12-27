"""Deterministic DAW project metadata parser with path/size guards (DAW-01..02)."""
from __future__ import annotations

import gzip
import io
import json
import os
import re
import shlex
import tempfile
import xml.etree.ElementTree as ET
import xml.parsers.expat as expat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sentinel_shared.graph_check import extract_wikilinks

from app.notes import mutate_note_document, parse_note_document

DEFAULT_MAX_FILE_BYTES: int = 25 * 1024 * 1024  # 25 MiB
DEFAULT_MAX_XML_BYTES: int = 20 * 1024 * 1024   # 20 MiB uncompressed XML guard
ALLOWED_EXTENSIONS: tuple[str, ...] = (".als", ".json", ".rpp")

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
class DawPlugin:
    """Normalized plugin or device metadata extracted from a DAW project."""

    name: str
    plugin_type: str
    track_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "plugin_type": self.plugin_type,
            "track_name": self.track_name,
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
    plugin_count: int = 0
    plugins: tuple[DawPlugin, ...] = ()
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
            "plugin_count": self.plugin_count,
            "plugins": [p.to_dict() for p in self.plugins],
            "source_path": self.source_path,
        }


def _default_daw_roots() -> tuple[str, ...]:
    configured = os.environ.get("MUSIC_ALLOWED_MEDIA_ROOTS", "")
    if configured.strip():
        return tuple(p.strip() for p in configured.split(os.pathsep) if p.strip())
    return ("/vault", "/tmp", tempfile.gettempdir())


def _resolve_contained_project_path(
    raw_str: str,
    roots: tuple[str | Path, ...],
) -> Path:
    resolved_str = os.path.realpath(raw_str)
    for candidate_root in roots:
        base = os.path.realpath(str(candidate_root))
        if resolved_str == base:
            return Path(base)
        if resolved_str.startswith(base + os.sep):
            return Path(resolved_str)
    raise DawParserError(
        f"Path {resolved_str} escapes allowed base directory / is outside allowed directories"
    )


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

    raw_str = str(path)
    if not raw_str or "\x00" in raw_str:
        raise DawParserError("Invalid null byte in DAW project path")
    if ".." in Path(raw_str).parts:
        raise DawParserError(f"Path traversal not allowed: {path!r}")

    roots = (base_dir,) if base_dir is not None else _default_daw_roots()
    resolved = _resolve_contained_project_path(raw_str, roots)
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


def _extract_als_track_plugins(
    track_elem: ET.Element,
    track_name: str,
) -> list[DawPlugin]:
    """Extract VST/VST3/AU plugins and Ableton native devices from a track."""
    plugins: list[DawPlugin] = []
    for devices_elem in track_elem.findall(".//Devices"):
        for dev in devices_elem:
            if dev.tag == "PluginDevice":
                desc = dev.find("PluginDesc")
                search_root = desc if desc is not None else dev
                extracted = False
                for info_tag, p_type in (
                    ("Vst3PluginInfo", "vst3"),
                    ("VstPluginInfo", "vst"),
                    ("AuPluginInfo", "au"),
                ):
                    info_elem = search_root.find(info_tag)
                    if info_elem is None:
                        continue
                    p_name = ""
                    for attr_tag in ("PlugName", "Name"):
                        name_node = info_elem.find(attr_tag)
                        if name_node is not None:
                            val = (name_node.attrib.get("Value") or "").strip()
                            if val:
                                p_name = val
                                break
                    if p_name:
                        plugins.append(
                            DawPlugin(
                                name=p_name,
                                plugin_type=p_type,
                                track_name=track_name,
                            )
                        )
                        extracted = True
                        break
                if not extracted:
                    user_name = dev.find("UserName")
                    fallback_name = (
                        (user_name.attrib.get("Value") or "").strip()
                        if user_name is not None
                        else ""
                    ) or "PluginDevice"
                    plugins.append(
                        DawPlugin(
                            name=fallback_name,
                            plugin_type="plugin",
                            track_name=track_name,
                        )
                    )
            else:
                user_name = dev.find("UserName")
                d_name = (
                    (user_name.attrib.get("Value") or "").strip()
                    if user_name is not None
                    else ""
                ) or dev.tag
                plugins.append(
                    DawPlugin(
                        name=d_name,
                        plugin_type="ableton_device",
                        track_name=track_name,
                    )
                )
    return plugins


def _parse_safe_xml(xml_text: str) -> ET.Element:
    """Parse XML using Expat with DTD/entity declarations explicitly rejected."""
    parser = expat.ParserCreate()
    stack: list[ET.Element] = []
    root_holder: list[ET.Element] = []

    def _reject_dtd(*_args: Any, **_kwargs: Any) -> None:
        raise DawParserError("XML DOCTYPE/ENTITY declarations are not permitted")

    def _start_element(name: str, attrs: dict[str, str]) -> None:
        elem = ET.Element(name, attrs)
        if stack:
            stack[-1].append(elem)
        else:
            root_holder.append(elem)
        stack.append(elem)

    def _end_element(_name: str) -> None:
        if stack:
            stack.pop()

    def _char_data(data: str) -> None:
        if not stack:
            return
        current = stack[-1]
        if len(current):
            last_child = current[-1]
            last_child.tail = (last_child.tail or "") + data
        else:
            current.text = (current.text or "") + data

    parser.StartDoctypeDeclHandler = _reject_dtd
    parser.EntityDeclHandler = _reject_dtd
    parser.UnparsedEntityDeclHandler = _reject_dtd
    parser.StartElementHandler = _start_element
    parser.EndElementHandler = _end_element
    parser.CharacterDataHandler = _char_data

    try:
        parser.Parse(xml_text.encode("utf-8"), True)
    except DawParserError:
        raise
    except expat.ExpatError as exc:
        raise DawParserError(f"Malformed Ableton .als XML: {exc}") from exc

    if not root_holder:
        raise DawParserError("Empty Ableton .als XML")
    return root_holder[0]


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

    root = _parse_safe_xml(xml_text)

    live_set = root.find("LiveSet")
    if live_set is None and root.tag == "LiveSet":
        live_set = root
    if live_set is None:
        raise DawParserError("Missing <LiveSet> element in Ableton .als XML")

    bpm = _extract_als_bpm(live_set)
    ts_num, ts_den = _extract_als_time_signature(live_set)
    time_sig = f"{ts_num}/{ts_den}" if ts_num and ts_den else None

    tracks: list[DawTrack] = []
    plugins: list[DawPlugin] = []

    for master_tag in ("MasterTrack", "MainTrack"):
        master_elem = live_set.find(master_tag)
        if master_elem is not None:
            plugins.extend(_extract_als_track_plugins(master_elem, "Master"))
            break

    tracks_container = live_set.find("Tracks")
    if tracks_container is not None:
        for idx, child in enumerate(tracks_container):
            track_type = _ABLETON_TRACK_TAGS.get(child.tag)
            if track_type is None:
                continue
            name = _extract_als_track_name(child, f"{track_type.title()} {idx + 1}")
            tracks.append(DawTrack(name=name, track_type=track_type, index=len(tracks)))
            plugins.extend(_extract_als_track_plugins(child, name))

    return DawProjectMetadata(
        daw_type="ableton",
        title=title,
        bpm=bpm,
        time_signature=time_sig,
        time_signature_numerator=ts_num,
        time_signature_denominator=ts_den,
        track_count=len(tracks),
        tracks=tuple(tracks),
        plugin_count=len(plugins),
        plugins=tuple(plugins),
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


def _extract_json_plugins(
    container: dict[str, Any],
    *,
    track_name: str | None = None,
) -> list[DawPlugin]:
    """Extract plugins/devices from a JSON project root or track object."""
    plugins: list[DawPlugin] = []
    for key, default_type in (
        ("plugins", "unknown"),
        ("Plugins", "unknown"),
        ("devices", "device"),
        ("Devices", "device"),
    ):
        raw_items = container.get(key)
        if not isinstance(raw_items, list):
            continue
        for item in raw_items:
            if isinstance(item, str):
                name = item.strip()
                if name:
                    plugins.append(
                        DawPlugin(
                            name=name,
                            plugin_type=default_type,
                            track_name=track_name,
                        )
                    )
            elif isinstance(item, dict):
                name = str(
                    item.get("name")
                    or item.get("Name")
                    or item.get("plugin")
                    or ""
                ).strip()
                if not name:
                    continue
                p_type = str(
                    item.get("type")
                    or item.get("plugin_type")
                    or item.get("format")
                    or default_type
                ).strip().lower()
                t_name = item.get("track_name")
                resolved_track = (
                    str(t_name).strip()
                    if isinstance(t_name, str) and t_name.strip()
                    else track_name
                )
                plugins.append(
                    DawPlugin(
                        name=name,
                        plugin_type=p_type or default_type,
                        track_name=resolved_track,
                    )
                )
    return plugins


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
    elif raw_daw == "reaper":
        daw_type = "reaper"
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

    plugins: list[DawPlugin] = _extract_json_plugins(data, track_name=None)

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
                plugins.extend(_extract_json_plugins(item, track_name=t_name))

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
        plugin_count=len(plugins),
        plugins=tuple(plugins),
        source_path=source_path,
    )


def _split_rpp_tokens(line: str) -> list[str]:
    """Split a REAPER .rpp line into tokens, tolerating unbalanced quotes."""
    try:
        return shlex.split(line)
    except ValueError:
        return line.split()


def _parse_rpp_plugin_line(
    tokens: list[str],
    *,
    track_name: str | None,
) -> DawPlugin | None:
    """Parse a REAPER FX chunk header line (<VST, <AU, <JS, <CLAP, <DX)."""
    if not tokens:
        return None
    tag = tokens[0].lstrip("<").upper()
    raw_name = tokens[1].strip() if len(tokens) > 1 else ""
    if not raw_name:
        return None

    upper_name = raw_name.upper()
    if tag == "VST":
        plugin_type = "vst3" if upper_name.startswith("VST3") else "vst"
    elif tag in ("AU", "JS", "CLAP", "DX"):
        plugin_type = tag.lower()
    else:
        plugin_type = "plugin"

    # Strip common REAPER prefix like "VST3: " or "AU: " if present
    clean_name = re.sub(r"^(?:VST3i?|VSTi?|AUi?|JS|CLAP|DX)\s*:\s*", "", raw_name, flags=re.IGNORECASE).strip()
    return DawPlugin(
        name=clean_name or raw_name,
        plugin_type=plugin_type,
        track_name=track_name,
    )


def parse_reaper_rpp_text(
    rpp_text: str,
    *,
    title: str = "Untitled REAPER Project",
    source_path: str | None = None,
) -> DawProjectMetadata:
    """Parse REAPER ``.rpp`` text project metadata and FX plugins."""
    if "<REAPER_PROJECT" not in rpp_text:
        raise DawParserError("Missing <REAPER_PROJECT> header in REAPER .rpp file")

    bpm: float | None = None
    ts_num: int | None = None
    ts_den: int | None = None
    sample_rate: int | None = None
    tracks: list[DawTrack] = []
    plugins: list[DawPlugin] = []

    stack: list[str] = []
    current_track_name: str | None = None
    current_track_index: int | None = None

    for raw_line in rpp_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == ">":
            if stack:
                popped = stack.pop()
                if popped == "TRACK":
                    current_track_name = None
                    current_track_index = None
            continue

        tokens = _split_rpp_tokens(line)
        if not tokens:
            continue

        if tokens[0].startswith("<"):
            tag = tokens[0][1:].upper()
            stack.append(tag)
            if tag == "TRACK":
                idx = len(tracks)
                current_track_index = idx
                current_track_name = f"Track {idx + 1}"
                tracks.append(DawTrack(name=current_track_name, track_type="track", index=idx))
            elif tag in ("VST", "AU", "JS", "CLAP", "DX"):
                t_name = current_track_name if "TRACK" in stack else (
                    "Master" if "MASTERFXLIST" in stack else None
                )
                plugin = _parse_rpp_plugin_line(tokens, track_name=t_name)
                if plugin is not None:
                    plugins.append(plugin)
            continue

        key = tokens[0].upper()
        if key == "TEMPO" and len(tokens) >= 2 and "TRACK" not in stack:
            parsed_bpm = _coerce_float(tokens[1])
            if parsed_bpm is not None and parsed_bpm > 0:
                bpm = round(parsed_bpm, 3)
            if len(tokens) >= 4:
                n = _coerce_int(tokens[2])
                d = _coerce_int(tokens[3])
                if n and d and n > 0 and d > 0:
                    ts_num, ts_den = n, d
        elif key == "SAMPLERATE" and len(tokens) >= 2 and "TRACK" not in stack:
            sr = _coerce_int(tokens[1])
            if sr is not None and sr > 0:
                sample_rate = sr
        elif key == "NAME" and len(tokens) >= 2 and current_track_index is not None and stack and stack[-1] == "TRACK":
            t_name = tokens[1].strip()
            if t_name:
                current_track_name = t_name
                old_track = tracks[current_track_index]
                tracks[current_track_index] = DawTrack(
                    name=t_name,
                    track_type=old_track.track_type,
                    index=old_track.index,
                )

    time_sig = f"{ts_num}/{ts_den}" if ts_num and ts_den else None
    return DawProjectMetadata(
        daw_type="reaper",
        title=title,
        bpm=bpm,
        time_signature=time_sig,
        time_signature_numerator=ts_num,
        time_signature_denominator=ts_den,
        sample_rate=sample_rate,
        track_count=len(tracks),
        tracks=tuple(tracks),
        plugin_count=len(plugins),
        plugins=tuple(plugins),
        source_path=source_path,
    )


_DAW_ALIASES: dict[str, str] = {
    "ableton": "ableton",
    "ableton_live": "ableton",
    "ableton live": "ableton",
    "live": "ableton",
    "logic": "logic",
    "logic_pro": "logic",
    "logic pro": "logic",
    "logicpro": "logic",
    "reaper": "reaper",
    "fl": "fl_studio",
    "fl_studio": "fl_studio",
    "fl studio": "fl_studio",
    "flstudio": "fl_studio",
    "pro_tools": "pro_tools",
    "pro tools": "pro_tools",
    "protools": "pro_tools",
    "cubase": "cubase",
    "bitwig": "bitwig",
    "studio_one": "studio_one",
    "studio one": "studio_one",
    "garageband": "garageband",
    "generic": "generic",
}

_EXT_TO_DAW: dict[str, str] = {
    ".als": "ableton",
    ".rpp": "reaper",
    ".logicx": "logic",
    ".logic": "logic",
    ".flp": "fl_studio",
    ".ptx": "pro_tools",
    ".ptf": "pro_tools",
    ".cpr": "cubase",
    ".bwproject": "bitwig",
    ".song": "studio_one",
    ".band": "garageband",
    ".json": "generic",
}


def detect_daw_type(
    path_or_name: str | Path,
    explicit_daw: str | None = None,
) -> str:
    """Detect canonical DAW type from explicit override or file extension."""
    if explicit_daw is not None and explicit_daw.strip():
        norm = explicit_daw.strip().lower()
        return _DAW_ALIASES.get(norm, norm)
    ext = Path(str(path_or_name).strip()).suffix.lower()
    return _EXT_TO_DAW.get(ext, "unknown")


def parse_daw_bytes(
    raw_bytes: bytes,
    *,
    filename: str,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_xml_bytes: int = DEFAULT_MAX_XML_BYTES,
) -> DawProjectMetadata:
    """Parse raw DAW project bytes based on ``filename`` extension."""
    if max_file_bytes <= 0:
        raise DawParserError("max_file_bytes must be > 0")
    if len(raw_bytes) > max_file_bytes:
        raise DawParserError(
            f"DAW project payload exceeds max size ({len(raw_bytes)} > {max_file_bytes} bytes)"
        )

    p = Path(filename)
    ext = p.suffix.lower()
    title = p.stem or "Untitled Project"
    if ext not in ALLOWED_EXTENSIONS:
        raise DawParserError(
            f"Unsupported DAW project extension {ext!r}; expected one of {ALLOWED_EXTENSIONS}"
        )

    if ext == ".als":
        return parse_ableton_als_bytes(
            raw_bytes,
            title=title if p.stem else "Untitled Live Set",
            source_path=filename,
            max_xml_bytes=max_xml_bytes,
        )
    if ext == ".rpp":
        try:
            rpp_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DawParserError(f"Unable to decode .rpp as UTF-8: {exc}") from exc
        return parse_reaper_rpp_text(
            rpp_text,
            title=title if p.stem else "Untitled REAPER Project",
            source_path=filename,
        )
    return parse_json_project(
        raw_bytes,
        default_title=title,
        source_path=filename,
    )


def parse_daw_project(
    path: str | Path,
    *,
    base_dir: str | Path | None = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_xml_bytes: int = DEFAULT_MAX_XML_BYTES,
) -> DawProjectMetadata:
    """Safely validate and parse an Ableton ``.als``, REAPER ``.rpp``, or ``.json`` project."""
    resolved = validate_project_path(
        path,
        base_dir=base_dir,
        max_file_bytes=max_file_bytes,
    )
    raw_bytes = resolved.read_bytes()
    return parse_daw_bytes(
        raw_bytes,
        filename=resolved.name,
        max_file_bytes=max_file_bytes,
        max_xml_bytes=max_xml_bytes,
    ) if resolved.suffix.lower() == ".rpp" else _parse_resolved_daw_bytes(
        resolved,
        raw_bytes,
        max_xml_bytes=max_xml_bytes,
    )


def _parse_resolved_daw_bytes(
    resolved: Path,
    raw_bytes: bytes,
    *,
    max_xml_bytes: int,
) -> DawProjectMetadata:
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


def attach_daw_to_note(
    note_content: str,
    meta: DawProjectMetadata,
    project_ref: str | None = None,
) -> str:
    """Attach DAW metadata to a markdown note's frontmatter, body, and ``_schema``.

    Preserves existing wikilinks in both the markdown body and ``_schema.wikilinks``.
    """
    parsed = parse_note_document(note_content)
    resolved_ref = project_ref or meta.source_path or meta.title

    fm_updates: dict[str, Any] = {
        "daw_type": meta.daw_type,
        "daw_project": resolved_ref,
        "daw_bpm": meta.bpm,
        "daw_tracks": meta.track_count,
        "daw_plugins": [p.name for p in meta.plugins],
    }

    daw_lines = [
        f"- **DAW:** {meta.daw_type}",
        f"- **Project:** {meta.title}",
    ]
    if resolved_ref:
        daw_lines.append(f"- **Reference:** {resolved_ref}")
    if meta.bpm is not None:
        daw_lines.append(f"- **BPM:** {meta.bpm}")
    if meta.time_signature:
        daw_lines.append(f"- **Time Signature:** {meta.time_signature}")
    if meta.key:
        daw_lines.append(f"- **Key:** {meta.key}")
    if meta.sample_rate is not None:
        daw_lines.append(f"- **Sample Rate:** {meta.sample_rate} Hz")
    daw_lines.append(f"- **Tracks:** {meta.track_count}")
    if meta.tracks:
        track_summary = ", ".join(f"{t.name} ({t.track_type})" for t in meta.tracks[:15])
        if len(meta.tracks) > 15:
            track_summary += f", ... (+{len(meta.tracks) - 15} more)"
        daw_lines.append(f"- **Track List:** {track_summary}")
    daw_lines.append(f"- **Plugins:** {meta.plugin_count}")
    if meta.plugins:
        plugin_summary = ", ".join(f"{p.name} [{p.plugin_type}]" for p in meta.plugins[:20])
        if len(meta.plugins) > 20:
            plugin_summary += f", ... (+{len(meta.plugins) - 20} more)"
        daw_lines.append(f"- **Plugin List:** {plugin_summary}")

    body_wikilinks = extract_wikilinks(parsed.body)
    existing_links = parsed.schema.get("wikilinks")
    if isinstance(existing_links, list):
        merged_links = list(existing_links)
        for wl in body_wikilinks:
            if wl not in merged_links:
                merged_links.append(wl)
    else:
        merged_links = body_wikilinks

    daw_context = meta.to_dict()
    if project_ref is not None:
        daw_context["project_ref"] = project_ref

    schema_updates: dict[str, Any] = {
        "wikilinks": merged_links,
        "daw_context": daw_context,
    }
    if not parsed.has_schema or "title" not in parsed.schema:
        schema_updates["title"] = parsed.frontmatter.get("title") or meta.title

    return mutate_note_document(
        note_content,
        frontmatter_updates=fm_updates,
        schema_updates=schema_updates,
        section_heading="## DAW Project",
        section_content="\n".join(daw_lines),
        section_mode="replace",
    )
