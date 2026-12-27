"""Route, note-format, collision, MUS-02, and graph-check tests for Wave 2B."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import yaml
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.seed import HUB_NOTES
from sentinel_shared.graph_check import build_graph_report, extract_wikilinks


class _InMemoryVaultClient:
    """Minimal in-memory ObsidianClient stand-in for route tests."""

    def __init__(self, initial_notes: dict[str, str] | None = None) -> None:
        self.notes: dict[str, str] = dict(initial_notes or {})

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)

    async def put_note(self, path: str, content: str) -> None:
        self.notes[path] = content


def _parse_frontmatter(markdown: str) -> dict:
    assert markdown.startswith("---\n")
    end = markdown.index("\n---\n", 4)
    return yaml.safe_load(markdown[4:end])


def _parse_trailing_schema(markdown: str) -> dict:
    stripped = markdown.rstrip()
    assert stripped.endswith("```")
    fence_start = stripped.rindex("```_schema")
    inner = stripped[fence_start + len("```_schema") : -3]
    return yaml.safe_load(inner)


@pytest.fixture
def vault_client() -> _InMemoryVaultClient:
    client = _InMemoryVaultClient(HUB_NOTES)
    app.state.obsidian_client = client
    return client


async def test_practice_log_happy_path_and_frontmatter(
    vault_client: _InMemoryVaultClient,
) -> None:
    payload = {
        "date": "2026-12-08",
        "instrument": "Acoustic Guitar",
        "duration_minutes": 45,
        "pieces": [
            {
                "name": "Blackbird",
                "bpm": 88,
                "target_bpm": 96,
                "notes": "Clean thumb independence",
            },
            {"name": "Etude Op. 10, No. 3"},
        ],
        "focus_area": "Right-hand fingerpicking",
        "mood": "Focused",
        "energy": 4,
        "pre_goal": "Smooth transitions at bar 16",
        "post_reflection": "Locked in at 88 BPM",
        "audio_ref": "recordings/2026-12-08-blackbird.m4a",
        "notes": "Keep wrist relaxed.",
    }
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post("/practice/log", json=payload)

    assert resp.status_code == 200
    data = resp.json()
    assert data == {
        "path": "music/practice-log/2026-12-08-acoustic-guitar.md",
        "date": "2026-12-08",
        "instrument": "Acoustic Guitar",
        "duration_minutes": 45,
        "piece_slugs": ["blackbird", "etude-op-10-no-3"],
        "routine_slug": None,
    }

    body = vault_client.notes[data["path"]]
    fm = _parse_frontmatter(body)
    assert fm["type"] == "practice-log"
    assert fm["date"] == "2026-12-08"
    assert fm["instrument"] == "Acoustic Guitar"
    assert fm["instrument_slug"] == "acoustic-guitar"
    assert fm["duration_minutes"] == 45
    assert fm["pieces"] == [
        {
            "name": "Blackbird",
            "slug": "blackbird",
            "bpm": 88,
            "target_bpm": 96,
        },
        {
            "name": "Etude Op. 10, No. 3",
            "slug": "etude-op-10-no-3",
            "bpm": None,
            "target_bpm": None,
        },
    ]
    assert fm["focus_area"] == "Right-hand fingerpicking"
    assert fm["mood"] == "Focused"
    assert fm["energy"] == 4
    assert fm["pre_goal"] == "Smooth transitions at bar 16"
    assert fm["post_reflection"] == "Locked in at 88 BPM"
    assert fm["audio_ref"] == "recordings/2026-12-08-blackbird.m4a"
    assert fm["listenbrainz_context"] is None
    assert fm["discogs_context"] is None

    assert "\n# Practice Log — 2026-12-08 (Acoustic Guitar)\n" in body
    assert "practice-log-index" in extract_wikilinks(body)

    schema = _parse_trailing_schema(body)
    assert schema["wikilinks"] == ["practice-log-index"]
    assert schema["piece_slugs"] == ["blackbird", "etude-op-10-no-3"]
    assert schema["listenbrainz_context"] is None
    assert schema["discogs_context"] is None


async def test_practice_log_defaults_utc_date_and_handles_collisions(
    vault_client: _InMemoryVaultClient,
) -> None:
    today_utc = datetime.now(timezone.utc).date().isoformat()
    payload = {"instrument": "Piano", "duration_minutes": 30}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        r1 = await client.post("/practice/log", json=payload)
        r2 = await client.post("/practice/log", json=payload)
        r3 = await client.post("/practice/log", json=payload)

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 200
    assert r1.json()["path"] == f"music/practice-log/{today_utc}-piano.md"
    assert r2.json()["path"] == f"music/practice-log/{today_utc}-piano-2.md"
    assert r3.json()["path"] == f"music/practice-log/{today_utc}-piano-3.md"


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"instrument": "", "duration_minutes": 20},
        {"instrument": "!!!", "duration_minutes": 20},
        {"instrument": "Piano", "duration_minutes": 0},
        {"instrument": "Piano", "duration_minutes": -5},
        {"instrument": "Piano", "duration_minutes": 20, "energy": 0},
        {"instrument": "Piano", "duration_minutes": 20, "energy": 6},
        {"instrument": "Piano", "duration_minutes": 20, "date": "12-08-2026"},
        {
            "instrument": "Piano",
            "duration_minutes": 20,
            "pieces": [{"name": "---"}],
        },
    ],
)
async def test_practice_log_validation_errors(
    vault_client: _InMemoryVaultClient,
    bad_payload: dict,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post("/practice/log", json=bad_payload)
    assert resp.status_code == 422


async def test_lesson_log_happy_path_and_collisions(
    vault_client: _InMemoryVaultClient,
) -> None:
    payload = {
        "date": "2026-12-08",
        "instrument": "Violin",
        "topics": ["Spiccato bow control", "Intonation in 3rd position"],
        "assignments": ["Kreutzer No. 2 at 72 BPM"],
        "pieces": ["Bach Partita No. 2"],
        "notes": "Focus on relaxed bow wrist.",
    }
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        r1 = await client.post("/lesson/log", json=payload)
        r2 = await client.post("/lesson/log", json=payload)

    assert r1.status_code == 200
    assert r2.status_code == 200
    d1 = r1.json()
    assert d1 == {
        "path": "music/lessons/2026-12-08.md",
        "date": "2026-12-08",
        "instructor": "Self",
        "topics": ["Spiccato bow control", "Intonation in 3rd position"],
        "piece_slugs": ["bach-partita-no-2"],
    }
    assert r2.json()["path"] == "music/lessons/2026-12-08-2.md"

    body = vault_client.notes[d1["path"]]
    fm = _parse_frontmatter(body)
    assert fm["type"] == "lesson"
    assert fm["instructor"] == "Self"
    assert fm["listenbrainz_context"] is None
    assert fm["discogs_context"] is None
    assert "lessons-index" in extract_wikilinks(body)

    schema = _parse_trailing_schema(body)
    assert schema["wikilinks"] == ["lessons-index"]
    assert schema["piece_slugs"] == ["bach-partita-no-2"]
    assert schema["listenbrainz_context"] is None
    assert schema["discogs_context"] is None


async def test_lesson_log_requires_non_empty_topics(
    vault_client: _InMemoryVaultClient,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post("/lesson/log", json={"topics": []})
    assert resp.status_code == 422


async def test_idea_capture_happy_path_reserved_fields_and_links(
    vault_client: _InMemoryVaultClient,
) -> None:
    # Seed a practice log so linked_sessions resolves in the graph check too
    vault_client.notes["music/practice-log/2026-12-08-piano.md"] = (
        "---\ntype: practice-log\n---\n\n# Practice\n\n- [[practice-log-index]]\n"
    )
    payload = {
        "title": "Midnight Waltz in Bm",
        "key": "B minor",
        "bpm": 112,
        "time_signature": "3/4",
        "chords": ["Bm7", "Em7", "A7", "Dmaj7", "Gmaj7"],
        "melody": "F#4 -> G4 -> F#4 -> D4",
        "instrument": "Piano",
        "linked_pieces": ["clair-de-lune"],
        "linked_sessions": ["2026-12-08-piano"],
        "notes": "Try rubato intro.",
    }
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        r1 = await client.post("/idea/capture", json=payload)
        r2 = await client.post("/idea/capture", json=payload)

    assert r1.status_code == 200
    assert r2.status_code == 200
    d1 = r1.json()
    assert d1 == {
        "path": "music/ideas/midnight-waltz-in-bm.md",
        "slug": "midnight-waltz-in-bm",
        "title": "Midnight Waltz in Bm",
        "wikilinks": ["ideas-index", "clair-de-lune", "2026-12-08-piano"],
    }
    assert r2.json()["path"] == "music/ideas/midnight-waltz-in-bm-2.md"
    assert r2.json()["slug"] == "midnight-waltz-in-bm-2"

    body = vault_client.notes[d1["path"]]
    fm = _parse_frontmatter(body)
    assert fm["type"] == "idea"
    assert fm["discogs_release_id"] is None
    assert fm["discogs_wantlist"] is False
    assert fm["discogs_notes"] is None
    assert fm["listenbrainz_recording_mbid"] is None
    assert "| Bm7 | Em7 | A7 | Dmaj7 |" in body
    assert "| Gmaj7 |" in body
    assert {"ideas-index", "clair-de-lune", "2026-12-08-piano"} <= extract_wikilinks(
        body
    )

    schema = _parse_trailing_schema(body)
    assert schema["title"] == "Midnight Waltz in Bm"
    assert schema["wikilinks"] == ["ideas-index", "clair-de-lune", "2026-12-08-piano"]
    assert schema["listenbrainz_context"] is None
    assert schema["discogs_context"] is None


async def test_zero_orphan_graph_with_hub_and_generated_notes(
    vault_client: _InMemoryVaultClient,
) -> None:
    """HUB_NOTES + newly generated practice/lesson/idea notes form a zero-orphan graph."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        r_practice = await client.post(
            "/practice/log",
            json={
                "date": "2026-12-08",
                "instrument": "Piano",
                "duration_minutes": 40,
                "pieces": [{"name": "Clair de Lune", "bpm": 60}],
            },
        )
        r_lesson = await client.post(
            "/lesson/log",
            json={
                "date": "2026-12-08",
                "instructor": "Prof. Lee",
                "topics": ["Pedaling"],
                "pieces": ["Clair de Lune"],
            },
        )
        r_idea = await client.post(
            "/idea/capture",
            json={
                "title": "Rainy Etude",
                "chords": ["Am", "F", "C", "G"],
                "linked_sessions": ["2026-12-08-piano"],
            },
        )

    assert r_practice.status_code == 200
    assert r_lesson.status_code == 200
    assert r_idea.status_code == 200

    report = build_graph_report(vault_client.notes)
    assert report.note_count == 7
    assert report.orphans == []


async def test_vault_write_error_returns_502() -> None:
    class _FailingVaultClient(_InMemoryVaultClient):
        async def put_note(self, path: str, content: str) -> None:
            req = httpx.Request("PUT", f"http://localhost:27123/vault/{path}")
            resp = httpx.Response(500, request=req)
            raise httpx.HTTPStatusError("vault error", request=req, response=resp)

    app.state.obsidian_client = _FailingVaultClient()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post(
            "/practice/log",
            json={"instrument": "Guitar", "duration_minutes": 15},
        )
    assert resp.status_code == 502


def test_mus02_no_sentinel_core_imports() -> None:
    """MUS-02: modules/music/app/** must never import sentinel_core or Vault Protocol."""
    import ast

    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in app_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("sentinel_core"), (
                        f"{py_file} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not module.startswith("sentinel_core"), (
                    f"{py_file} imports from {module}"
                )
                for alias in node.names:
                    assert alias.name not in {"ObsidianVault", "Vault"}, (
                        f"{py_file} imports {alias.name} from {module}"
                    )


def test_parse_and_mutate_note_document_unit() -> None:
    """Unit tests for parse_note_document and mutate_note_document."""
    from app.notes import mutate_note_document, parse_note_document

    sample = (
        "---\n"
        "type: practice-log\n"
        "instrument: Guitar\n"
        "---\n\n"
        "# Practice Log\n\n"
        "## Session Details\n"
        "- **Instrument:** Guitar\n\n"
        "## Links\n"
        "- [[practice-log-index]]\n\n"
        "```_schema\n"
        "title: Practice Log\n"
        "wikilinks:\n"
        "- practice-log-index\n"
        "```\n"
    )
    parsed = parse_note_document(sample)
    assert parsed.frontmatter == {"type": "practice-log", "instrument": "Guitar"}
    assert "## Session Details" in parsed.body
    assert "```_schema" not in parsed.body
    assert parsed.has_schema is True
    assert parsed.schema["wikilinks"] == ["practice-log-index"]

    # Replace section + add wikilink + update frontmatter & schema
    updated = mutate_note_document(
        sample,
        frontmatter_updates={"daw_type": "ableton"},
        schema_updates={"daw_type": "ableton"},
        section_heading="## DAW Project",
        section_content="- **DAW:** ableton",
        section_mode="replace",
        wikilinks_to_add=["[[my-routine.md]]"],
    )
    reparsed = parse_note_document(updated)
    assert reparsed.frontmatter["daw_type"] == "ableton"
    assert reparsed.frontmatter["instrument"] == "Guitar"
    assert "## DAW Project\n- **DAW:** ableton" in reparsed.body
    assert "- [[my-routine]]" in reparsed.body
    assert reparsed.schema["daw_type"] == "ableton"
    assert reparsed.schema["wikilinks"] == ["practice-log-index", "my-routine"]

    # Append mode to existing section
    appended = mutate_note_document(
        updated,
        section_heading="## DAW Project",
        section_content="- **BPM:** 120",
        section_mode="append",
    )
    assert "## DAW Project\n- **DAW:** ableton\n- **BPM:** 120" in appended

    # Note without _schema does not invent _schema unless schema_updates is passed
    no_schema = "---\ntype: routine\n---\n\n# Routine\n"
    mutated_no_schema = mutate_note_document(
        no_schema,
        frontmatter_updates={"completed": True},
        section_heading="Feedback",
        section_content="- Great session",
        section_mode="append",
    )
    assert "```_schema" not in mutated_no_schema
    assert "## Feedback\n- Great session" in mutated_no_schema


async def test_practice_log_with_routine_slug_daw_and_listenbrainz(
    vault_client: _InMemoryVaultClient,
    monkeypatch,
) -> None:
    """Practice log links routine, updates routine note best-effort, and enriches listens."""
    from types import SimpleNamespace
    from app import config as music_config

    vault_client.notes["music/routines/daily-guitar.md"] = (
        "---\n"
        "type: routine\n"
        "slug: daily-guitar\n"
        "completed: false\n"
        "---\n\n"
        "# Daily Guitar\n\n"
        "## Links\n"
        "- [[routines-index]]\n"
    )
    monkeypatch.setattr(music_config.settings, "music_listenbrainz_enabled", True)
    app.state.listenbrainz_poller = SimpleNamespace(
        recent_listens=[
            {
                "listened_at": 1700000000,
                "artist_name": "Miles Davis",
                "track_name": "So What",
                "release_name": "Kind of Blue",
                "recording_mbid": "mbid-123",
            }
        ]
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.post(
                "/practice/log",
                json={
                    "date": "2026-12-09",
                    "instrument": "Guitar",
                    "duration_minutes": 30,
                    "routine_slug": "daily-guitar",
                    "daw_project": "projects/so-what.als",
                    "daw_type": "ableton",
                },
            )
    finally:
        app.state.listenbrainz_poller = None

    assert resp.status_code == 200
    data = resp.json()
    assert data["routine_slug"] == "daily-guitar"

    note = vault_client.notes[data["path"]]
    fm = _parse_frontmatter(note)
    assert fm["routine_slug"] == "daily-guitar"
    assert fm["daw_project"] == "projects/so-what.als"
    assert fm["daw_type"] == "ableton"
    assert fm["listenbrainz_context"]["listen_count"] == 1
    assert "daily-guitar" in extract_wikilinks(note)
    schema = _parse_trailing_schema(note)
    assert "daily-guitar" in schema["wikilinks"]
    assert schema["daw_project"] == "projects/so-what.als"
    assert schema["listenbrainz_context"]["listen_count"] == 1

    updated_routine = vault_client.notes["music/routines/daily-guitar.md"]
    routine_fm = _parse_frontmatter(updated_routine)
    assert routine_fm["completed"] is True
    assert routine_fm["session_logs"][-1]["session_path"] == data["path"]
    assert "## Session Logs" in updated_routine


async def test_practice_log_missing_routine_does_not_fail(
    vault_client: _InMemoryVaultClient,
) -> None:
    """Missing routine note is handled best-effort without failing /practice/log."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post(
            "/practice/log",
            json={
                "date": "2026-12-09",
                "instrument": "Piano",
                "duration_minutes": 25,
                "routine_slug": "nonexistent-routine",
            },
        )
    assert resp.status_code == 200
    assert resp.json()["routine_slug"] == "nonexistent-routine"


async def test_idea_capture_with_daw_fields(
    vault_client: _InMemoryVaultClient,
) -> None:
    """Idea capture emits daw_project and daw_type in frontmatter, details, and _schema."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post(
            "/idea/capture",
            json={
                "title": "Synthwave Sketch",
                "daw_project": "projects/synthwave.als",
                "daw_type": "ableton",
            },
        )
    assert resp.status_code == 200
    note = vault_client.notes[resp.json()["path"]]
    fm = _parse_frontmatter(note)
    assert fm["daw_project"] == "projects/synthwave.als"
    assert fm["daw_type"] == "ableton"
    assert "**DAW Project:** projects/synthwave.als" in note
    schema = _parse_trailing_schema(note)
    assert schema["daw_project"] == "projects/synthwave.als"
    assert schema["daw_type"] == "ableton"
