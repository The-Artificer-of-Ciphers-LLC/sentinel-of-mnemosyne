"""End-to-end smoke test exercising Discord ``dispatch_music()`` against the real FastAPI app.

Runs the full v0.6.0 Music Module lifecycle via ``interfaces/discord/music_dispatch.py``
over ``httpx.ASGITransport`` backed by an in-memory Obsidian vault seeded with
``HUB_NOTES``, then verifies ``sentinel_shared.graph_check.build_graph_report()``
reports zero orphans across the entire resulting vault.
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import wave

from fastapi import FastAPI
import httpx
import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DISCORD_DIR = str(_REPO_ROOT / "interfaces" / "discord")
if _DISCORD_DIR not in sys.path:
    sys.path.insert(0, _DISCORD_DIR)

from music_dispatch import dispatch_music  # noqa: E402
from sentinel_shared.graph_check import build_graph_report  # noqa: E402

from app.main import app as music_app  # noqa: E402
from app.seed import HUB_NOTES  # noqa: E402


class _FakeObsidianVault:
    """In-memory ObsidianClientCore-compatible vault for E2E smoke testing."""

    def __init__(self, initial_notes: dict[str, str] | None = None) -> None:
        self.notes: dict[str, str] = dict(initial_notes or {})

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)

    async def put_note(self, path: str, content: str) -> None:
        self.notes[path] = content

    async def list_directory(self, prefix: str) -> list[str]:
        norm = prefix.rstrip("/") + "/"
        return sorted(path for path in self.notes if path.startswith(norm))

    async def patch_frontmatter_field(self, path: str, field: str, value: object) -> None:
        content = self.notes.get(path)
        if content is None or not content.startswith("---\n"):
            return
        end_idx = content.find("\n---\n", 4)
        if end_idx == -1:
            return
        fm = yaml.safe_load(content[4:end_idx]) or {}
        if not isinstance(fm, dict):
            return
        fm[field] = value
        dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).rstrip()
        self.notes[path] = f"---\n{dumped}\n---\n{content[end_idx + 5:]}"


class _TestSentinelClient:
    """Minimal SentinelClient stub forwarding POST /modules/music/... via http_client."""

    def __init__(self, core_url: str, api_key: str) -> None:
        self._core_url = core_url.rstrip("/")
        self._api_key = api_key

    async def post_to_module(
        self,
        route: str,
        payload: dict[str, object],
        http_client: httpx.AsyncClient,
    ) -> dict:
        resp = await http_client.post(
            f"{self._core_url}/{route.lstrip('/')}",
            json=payload,
            headers={"X-Sentinel-Key": self._api_key},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()


def _make_sine_wav_b64(freq_hz: float = 440.0, duration_s: float = 0.5, sample_rate: int = 16000) -> str:
    """Generate a valid mono 16-bit PCM WAV sine wave encoded as base64."""
    num_samples = int(sample_rate * duration_s)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            sample = int(16000 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return base64.b64encode(buf.getvalue()).decode("ascii")


@pytest.mark.asyncio
async def test_music_v060_full_e2e_lifecycle_zero_orphans(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise all v0.6.0 :music commands end-to-end and assert zero vault orphans."""
    vault = _FakeObsidianVault(HUB_NOTES)
    music_app.state.obsidian_client = vault
    music_app.state.listenbrainz_poller = None

    # Ensure external integrations remain disabled to verify fail-soft behavior.
    from app import config as music_config

    monkeypatch.setattr(music_config.settings, "music_listenbrainz_enabled", False)
    monkeypatch.setattr(music_config.settings, "music_discogs_enabled", False)

    gateway = FastAPI()
    gateway.mount("/modules/music", music_app)

    core_url = "http://music-e2e"
    api_key = os.environ.get("SENTINEL_API_KEY", "test-key-for-pytest")
    sentinel_client = _TestSentinelClient(core_url, api_key)

    async def run(args: str) -> str:
        return await dispatch_music(
            args=args,
            user_id="e2e-user",
            sentinel_client=sentinel_client,
            http_client=http_client,
            core_url=core_url,
            api_key=api_key,
        )

    wav_b64 = _make_sine_wav_b64()
    daw_proj = tmp_path / "demo_session.json"
    daw_proj.write_text(
        json.dumps(
            {
                "title": "Demo Synth Jam",
                "daw": "ableton",
                "bpm": 124.0,
                "key": "Am",
                "tracks": [{"name": "Bass", "plugins": ["Serum"]}, {"name": "Drums", "plugins": []}],
            }
        ),
        encoding="utf-8",
    )

    transport = httpx.ASGITransport(app=gateway)
    async with httpx.AsyncClient(transport=transport, base_url=core_url) as http_client:
        # 1. Health / status
        status_out = await run("status")
        assert "ok" in status_out.lower()

        # 2. Practice log, lesson, idea
        log_out = await run(
            "log electric-guitar | 45 | pieces=Autumn Leaves@118/128 | "
            "focus=arpeggios | mood=focused | energy=4 | goal=Clean 8ths | "
            "reflection=Smooth transitions | date=2026-12-20"
        )
        assert "error" not in log_out.lower(), log_out
        assert "music/practice-log/" in log_out

        lesson_out = await run(
            "lesson Sweep picking, Triads | instructor=Alex | instrument=electric-guitar | "
            "assignments=Metronome 90bpm | pieces=Autumn Leaves | date=2026-12-21"
        )
        assert "error" not in lesson_out.lower(), lesson_out
        assert "music/lessons/" in lesson_out

        idea_out = await run(
            "idea Midnight Riff | key=Am | bpm=122 | time=4/4 | chords=Am,F,C,G | "
            "instrument=electric-guitar | pieces=Autumn Leaves"
        )
        assert "error" not in idea_out.lower(), idea_out
        assert "music/ideas/midnight-riff.md" in idea_out

        # 3. History, stats, streak
        hist_out = await run("history Autumn Leaves")
        assert "autumn-leaves" in hist_out.lower()
        stats_out = await run("stats")
        assert "45" in stats_out or "min" in stats_out.lower()
        streak_out = await run("streak")
        assert "streak" in streak_out.lower()

        # 4. Routine build, multi-week plan, list, feedback
        routine_out = await run("routine electric-guitar minutes=30 level=intermediate save=true")
        assert "error" not in routine_out.lower(), routine_out
        assert "music/routines/" in routine_out

        plan_out = await run("routine plan electric-guitar weeks=3 sessions=4 minutes=45 level=intermediate goal=Speed save=true")
        assert "error" not in plan_out.lower(), plan_out
        assert "music/routines/" in plan_out

        routines_list_out = await run("routines")
        assert "error" not in routines_list_out.lower(), routines_list_out
        slug_match = re.search(r"`([a-z0-9-]+)`", routines_list_out)
        assert slug_match is not None, f"Could not find routine slug in: {routines_list_out}"
        routine_slug = slug_match.group(1)

        feedback_out = await run(f"routine feedback {routine_slug} Great warmups | rating=5 | completed=true")
        assert "error" not in feedback_out.lower(), feedback_out

        # 5. Metronome, tap, tuner, tuner presets
        metro_out = await run("metronome 120 time=4/4 bars=2 sub=2 countin=1")
        assert "120" in metro_out
        tap_out = await run("tap 0,500,1000,1500")
        assert "120" in tap_out
        tuner_out = await run("tuner 440 preset=guitar_standard")
        assert "A4" in tuner_out
        presets_out = await run("tuner presets")
        assert "guitar_standard" in presets_out

        # 6. Audio analyze & transcribe (save=true creates an idea note)
        analyze_out = await run(f"audio analyze b64:{wav_b64} | note=music/ideas/midnight-riff.md")
        assert "error" not in analyze_out.lower(), analyze_out
        assert "Audio Analysis" in analyze_out

        transcribe_out = await run(
            f"audio transcribe b64:{wav_b64} | title=Sine Sketch | instrument=electric-guitar | save=true"
        )
        assert "error" not in transcribe_out.lower(), transcribe_out
        assert "music/ideas/" in transcribe_out

        # 7. DAW parse & link
        daw_parse_out = await run(
            f"daw parse {daw_proj} | create=idea | instrument=electric-guitar | title=DAW Sketch"
        )
        assert "error" not in daw_parse_out.lower(), daw_parse_out
        assert "music/ideas/" in daw_parse_out

        daw_link_out = await run(f"daw link music/ideas/midnight-riff.md | {daw_proj} | daw=ableton")
        assert "error" not in daw_link_out.lower(), daw_link_out
        assert "Linked" in daw_link_out

        # 8. Gamification: goal set, goals, goal update, badges
        goal_set_out = await run(
            "goal set Weekly Hours | total_minutes=300 | instrument=electric-guitar | deadline=2026-12-31"
        )
        assert "error" not in goal_set_out.lower(), goal_set_out
        gid_match = re.search(r"goal `([^`]+)`", goal_set_out)
        assert gid_match is not None, f"Could not find goal_id in: {goal_set_out}"
        goal_id = gid_match.group(1)

        goals_out = await run("goals")
        assert goal_id in goals_out

        goal_update_out = await run(f"goal update {goal_id} | status=completed")
        assert "error" not in goal_update_out.lower(), goal_update_out
        assert "completed" in goal_update_out.lower()

        badges_out = await run("badges")
        assert "Badges" in badges_out

        # 9. Discovery (fail-soft when disabled)
        for cmd in ("listens", "discogs", "want 12345", "recs"):
            out = await run(cmd)
            assert "Music module error (HTTP 5" not in out, f"{cmd} returned 5xx: {out}"

    # Verify vault grew with all created notes and has ZERO orphans under graph_check
    assert len(vault.notes) >= len(HUB_NOTES) + 7
    report = build_graph_report(vault.notes)
    assert report.orphans == [], f"Orphaned notes detected: {report.orphans}"
