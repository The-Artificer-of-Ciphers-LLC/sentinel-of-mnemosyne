"""Unit tests for scripts/release.py and release-components.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import release  # noqa: E402

REPO_ROOT = SCRIPTS_DIR.parent


def _make_temp_repo(tmp_path: Path) -> Path:
    """Create a minimal multi-component repo fixture for isolated mutation tests."""
    manifest = {
        "schema_version": 1,
        "components": {
            "core": {
                "display_name": "Sentinel Core",
                "tag_prefix": "core-v",
                "legacy_tag_prefixes": ["v"],
                "path": "sentinel-core",
                "version_files": [
                    {"path": "sentinel-core/pyproject.toml", "type": "pyproject"},
                    {"path": "sentinel-core/app/main.py", "type": "fastapi_version"},
                ],
                "changelog": "sentinel-core/CHANGELOG.md",
                "depends_on": ["shared"],
                "docker": {
                    "context": "./sentinel-core",
                    "dockerfile": "./sentinel-core/Dockerfile",
                    "image": "ghcr.io/the-artificer-of-ciphers-llc/sentinel-core",
                    "build_contexts": {"shared": "./shared"},
                },
            },
            "shared": {
                "display_name": "Sentinel Shared Library",
                "tag_prefix": "shared-v",
                "legacy_tag_prefixes": [],
                "path": "shared",
                "version_files": [
                    {"path": "shared/pyproject.toml", "type": "pyproject"},
                ],
                "changelog": "shared/CHANGELOG.md",
                "depends_on": [],
                "docker": None,
            },
            "discord": {
                "display_name": "Discord Interface",
                "tag_prefix": "discord-v",
                "legacy_tag_prefixes": [],
                "path": "interfaces/discord",
                "version_files": [
                    {"path": "interfaces/discord/pyproject.toml", "type": "pyproject"},
                ],
                "changelog": "interfaces/discord/CHANGELOG.md",
                "depends_on": [],
                "docker": {
                    "context": ".",
                    "dockerfile": "./interfaces/discord/Dockerfile",
                    "image": "ghcr.io/the-artificer-of-ciphers-llc/sentinel-discord",
                    "build_contexts": {},
                },
            },
        },
    }
    (tmp_path / "release-components.json").write_text(json.dumps(manifest), encoding="utf-8")

    (tmp_path / "sentinel-core" / "app").mkdir(parents=True)
    (tmp_path / "sentinel-core" / "pyproject.toml").write_text(
        '[project]\nname = "sentinel-core"\nversion = "0.54.3"\n', encoding="utf-8"
    )
    (tmp_path / "sentinel-core" / "app" / "main.py").write_text(
        'app = FastAPI(title="Sentinel Core", version="0.54.3")\n', encoding="utf-8"
    )
    (tmp_path / "sentinel-core" / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
    (tmp_path / "sentinel-core" / "Dockerfile").write_text("FROM python:3.12\n", encoding="utf-8")

    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "pyproject.toml").write_text(
        '[project]\nname = "sentinel-shared"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    (tmp_path / "shared" / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")

    (tmp_path / "interfaces" / "discord").mkdir(parents=True)
    (tmp_path / "interfaces" / "discord" / "pyproject.toml").write_text(
        '[project]\nname = "sentinel-discord"\nversion = "0.2.1"\n', encoding="utf-8"
    )
    (tmp_path / "interfaces" / "discord" / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
    (tmp_path / "interfaces" / "discord" / "Dockerfile").write_text("FROM python:3.12\n", encoding="utf-8")

    return tmp_path


def test_real_repo_manifest_check_passes() -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")
    assert set(manifest["components"].keys()) == {
        "core",
        "shared",
        "discord",
        "pathfinder",
        "music",
    }
    ok, errors = release.check_components(manifest, REPO_ROOT)
    assert ok, f"Unexpected check errors: {errors}"


def test_list_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    rc = release.main(["list", "--json"], repo_root=REPO_ROOT)
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    by_id = {row["component"]: row for row in data}
    import re
    for cid in ("core", "shared", "discord", "pathfinder", "music"):
        assert re.match(r"^\d+\.\d+\.\d+$", by_id[cid]["version"]), f"{cid}: {by_id[cid]['version']}"


def test_check_detects_version_mismatch(tmp_path: Path) -> None:
    repo = _make_temp_repo(tmp_path)
    (repo / "sentinel-core" / "app" / "main.py").write_text(
        'app = FastAPI(title="Sentinel Core", version="0.54.0")\n', encoding="utf-8"
    )
    manifest = release.load_manifest(repo / "release-components.json")
    ok, errors = release.check_components(manifest, repo, component_id="core")
    assert not ok
    assert any("version mismatch" in err for err in errors)


def test_check_expected_version(tmp_path: Path) -> None:
    repo = _make_temp_repo(tmp_path)
    manifest = release.load_manifest(repo / "release-components.json")
    ok, _ = release.check_components(
        manifest, repo, component_id="core", expected_version="0.54.3"
    )
    assert ok
    ok_bad, errors = release.check_components(
        manifest, repo, component_id="core", expected_version="0.55.0"
    )
    assert not ok_bad
    assert any("!= expected" in err for err in errors)


@pytest.mark.parametrize(
    ("current", "target", "expected"),
    [
        ("0.54.3", "patch", "0.54.4"),
        ("0.54.3", "minor", "0.55.0"),
        ("0.54.3", "major", "1.0.0"),
        ("0.54.3", "1.2.3", "1.2.3"),
        ("0.54.3", "0.55.0-rc.1", "0.55.0-rc.1"),
    ],
)
def test_compute_next_version(current: str, target: str, expected: str) -> None:
    assert release.compute_next_version(current, target) == expected


def test_compute_next_version_rejects_invalid() -> None:
    with pytest.raises(ValueError):
        release.compute_next_version("0.54.3", "not-a-version")


def test_bump_dry_run_and_write(tmp_path: Path) -> None:
    repo = _make_temp_repo(tmp_path)
    rc_dry = release.main(["bump", "core", "minor", "--dry-run"], repo_root=repo)
    assert rc_dry == 0
    assert 'version = "0.54.3"' in (repo / "sentinel-core" / "pyproject.toml").read_text(encoding="utf-8")

    rc_real = release.main(["bump", "core", "minor"], repo_root=repo)
    assert rc_real == 0
    assert 'version = "0.55.0"' in (repo / "sentinel-core" / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version="0.55.0"' in (repo / "sentinel-core" / "app" / "main.py").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("tag", "component", "version", "legacy", "prerelease"),
    [
        ("core-v0.54.3", "core", "0.54.3", False, None),
        ("v0.54.3", "core", "0.54.3", True, None),
        ("core-v0.55.0-rc.1", "core", "0.55.0-rc.1", False, "rc.1"),
        ("discord-v0.2.1", "discord", "0.2.1", False, None),
        ("pathfinder-v1.1.2", "pathfinder", "1.1.2", False, None),
        ("music-v0.1.0", "music", "0.1.0", False, None),
        ("shared-v0.1.0", "shared", "0.1.0", False, None),
    ],
)
def test_resolve_tag(
    tag: str, component: str, version: str, legacy: bool, prerelease: str | None
) -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")
    resolved = release.resolve_tag(tag, manifest)
    assert resolved["component"] == component
    assert resolved["version"] == version
    assert resolved["legacy"] is legacy
    assert resolved["prerelease"] == prerelease


@pytest.mark.parametrize("bad_tag", ["unknown-v1.0.0", "core-vnotsemver", "v0.40"])
def test_resolve_tag_invalid(bad_tag: str) -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")
    with pytest.raises(ValueError):
        release.resolve_tag(bad_tag, manifest)


def test_compute_affected_propagation() -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")

    assert release.compute_affected(["interfaces/discord/bot.py"], manifest) == ["discord"]
    assert release.compute_affected(["modules/music/app/main.py"], manifest) == ["music"]

    # shared/ changes must propagate to core, discord, pathfinder, music
    affected_shared = release.compute_affected(["shared/sentinel_shared/obsidian.py"], manifest)
    assert set(affected_shared) == {"core", "shared", "discord", "pathfinder", "music"}

    # workflow/manifest changes must trigger all components
    affected_ci = release.compute_affected([".github/workflows/ci.yml"], manifest)
    assert set(affected_ci) == {"core", "shared", "discord", "pathfinder", "music"}

    assert release.compute_affected([], manifest) == []


def test_build_affected_payload() -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")
    payload = release.build_affected_payload(["shared", "music"], manifest)
    assert payload["has_changes"] is True
    assert len(payload["test_matrix"]) == 2
    # shared has docker=null, so only music appears in docker_matrix
    assert len(payload["docker_matrix"]) == 1
    assert payload["docker_matrix"][0]["component"] == "music"
    assert payload["docker_matrix"][0]["build_contexts"] == "shared=./shared"


def test_resolve_solution_tag() -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")
    resolved = release.resolve_tag("sentinel-v0.58.0", manifest)
    assert resolved["component"] == "solution"
    assert resolved["version"] == "0.58.0"
    assert resolved["tag_prefix"] == "sentinel-v"
    assert resolved["legacy"] is False


def test_solution_check_and_bundle_manifest(tmp_path: Path) -> None:
    manifest = release.load_manifest(REPO_ROOT / "release-components.json")
    ok, errors = release.check_components(
        manifest,
        REPO_ROOT,
        component_id="solution",
        expected_version=manifest["solution"]["version"],
    )
    assert ok, f"Unexpected solution check errors: {errors}"

    out_dir = tmp_path / "dist"
    rc = release.main(
        ["bundle-manifest", "--version", "0.58.0", "--out", str(out_dir)],
        repo_root=REPO_ROOT,
    )
    assert rc == 0
    bom = json.loads((out_dir / "release-bom.json").read_text(encoding="utf-8"))
    assert bom["solution_tag"] == "sentinel-v0.58.0"
    assert set(bom["components"].keys()) == {"core", "shared", "discord", "pathfinder", "music"}
    pinned = (out_dir / "docker-compose.ghcr.yml").read_text(encoding="utf-8")
    assert "sentinel-core:sentinel-v0.58.0" in pinned
    assert "sentinel-discord:sentinel-v0.58.0" in pinned
    assert "sentinel-pathfinder:sentinel-v0.58.0" in pinned
    assert "sentinel-music:sentinel-v0.58.0" in pinned
    for img in ("sentinel-core", "sentinel-discord", "sentinel-pathfinder", "sentinel-music"):
        assert f"{img}:latest" not in pinned
    assert (out_dir / "env.sample").is_file()
    notes = (out_dir / "release-notes.md").read_text(encoding="utf-8")
    assert "env.sample" in notes
    assert "Sentinel of Mnemosyne 0.58.0" in notes
