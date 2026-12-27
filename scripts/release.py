#!/usr/bin/env python3
"""Component-scoped release manifest and CI helper for Sentinel of Mnemosyne.

Zero third-party dependencies (Python 3.12+ stdlib only).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "release-components.json"

SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)

FASTAPI_VERSION_RE = re.compile(r'(version\s*=\s*")([^"]+)(")')
PYPROJECT_VERSION_RE = re.compile(r'^(version\s*=\s*")([^"]+)(")', re.MULTILINE)

GLOBAL_TRIGGER_PREFIXES = (
    ".github/workflows/",
    "release-components.json",
    "scripts/release.py",
    "docker-compose.yml",
)


def load_manifest(manifest_path: Path = MANIFEST_PATH) -> dict[str, Any]:
    """Load and return the release-components.json manifest."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    with manifest_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if "components" not in data or not isinstance(data["components"], dict):
        raise ValueError("Invalid manifest: missing 'components' object")
    return data


def read_version_from_file(file_path: Path, file_type: str) -> str:
    """Read the declared version string from a component version file."""
    if not file_path.is_file():
        raise FileNotFoundError(f"Version file not found: {file_path}")

    if file_type == "pyproject":
        with file_path.open("rb") as fh:
            parsed = tomllib.load(fh)
        version = parsed.get("project", {}).get("version")
        if not isinstance(version, str) or not version:
            raise ValueError(f"Missing [project].version in {file_path}")
        return version

    if file_type == "fastapi_version":
        content = file_path.read_text(encoding="utf-8")
        match = FASTAPI_VERSION_RE.search(content)
        if not match:
            raise ValueError(f"Could not find FastAPI version=... in {file_path}")
        return match.group(2)

    raise ValueError(f"Unsupported version file type: {file_type}")


def write_version_to_file(file_path: Path, file_type: str, new_version: str) -> None:
    """Update the version string in a component version file."""
    content = file_path.read_text(encoding="utf-8")

    if file_type == "pyproject":
        updated, count = PYPROJECT_VERSION_RE.subn(
            rf"\g<1>{new_version}\g<3>", content, count=1
        )
    elif file_type == "fastapi_version":
        updated, count = FASTAPI_VERSION_RE.subn(
            rf"\g<1>{new_version}\g<3>", content, count=1
        )
    else:
        raise ValueError(f"Unsupported version file type: {file_type}")

    if count != 1:
        raise ValueError(f"Failed to update version in {file_path} (type={file_type})")
    file_path.write_text(updated, encoding="utf-8")


def parse_semver(version: str) -> re.Match[str]:
    """Validate and parse a semantic version string."""
    match = SEMVER_RE.match(version)
    if not match:
        raise ValueError(f"Invalid semantic version: {version!r}")
    return match


def compute_next_version(current: str, target: str) -> str:
    """Compute the next semantic version given a bump keyword or explicit version."""
    match = parse_semver(current)
    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch"))

    if target == "major":
        return f"{major + 1}.0.0"
    if target == "minor":
        return f"{major}.{minor + 1}.0"
    if target == "patch":
        return f"{major}.{minor}.{patch + 1}"

    parse_semver(target)
    return target


def get_component_version(component_cfg: dict[str, Any], repo_root: Path) -> str:
    """Return the primary version of a component from its first version_file."""
    version_files = component_cfg.get("version_files", [])
    if not version_files:
        raise ValueError("Component has no version_files configured")
    first = version_files[0]
    return read_version_from_file(repo_root / first["path"], first["type"])


def resolve_tag(
    tag: str, manifest: dict[str, Any]
) -> dict[str, Any]:
    """Resolve a git release tag to its component id (or 'solution') and semantic version."""
    solution = manifest.get("solution")
    candidates: list[tuple[str, str, bool]] = []
    if isinstance(solution, dict) and solution.get("tag_prefix"):
        candidates.append((solution["tag_prefix"], "solution", False))

    components = manifest["components"]
    for comp_id, cfg in components.items():
        candidates.append((cfg["tag_prefix"], comp_id, False))
        for legacy_prefix in cfg.get("legacy_tag_prefixes", []):
            candidates.append((legacy_prefix, comp_id, True))

    # Match longest prefix first so specific prefixes (e.g. core-v) beat legacy (v).
    candidates.sort(key=lambda item: len(item[0]), reverse=True)

    for prefix, comp_id, is_legacy in candidates:
        if tag.startswith(prefix):
            version = tag[len(prefix) :]
            try:
                match = parse_semver(version)
            except ValueError as exc:
                raise ValueError(
                    f"Tag {tag!r} matched prefix {prefix!r} for component {comp_id!r}, "
                    f"but {version!r} is not a valid semver"
                ) from exc
            return {
                "component": comp_id,
                "version": version,
                "tag": tag,
                "tag_prefix": prefix,
                "legacy": is_legacy,
                "prerelease": match.group("prerelease"),
            }

    raise ValueError(f"Tag {tag!r} does not match any component prefix")


def check_components(
    manifest: dict[str, Any],
    repo_root: Path,
    component_id: str | None = None,
    expected_version: str | None = None,
) -> tuple[bool, list[str]]:
    """Validate version alignment and required files for components and solution."""
    components = manifest["components"]
    solution = manifest.get("solution")
    check_solution = False

    if component_id == "solution":
        if not isinstance(solution, dict):
            return False, ["Manifest missing 'solution' block"]
        targets: dict[str, Any] = {}
        check_solution = True
    elif component_id is not None:
        if component_id not in components:
            return False, [f"Unknown component: {component_id}"]
        targets = {component_id: components[component_id]}
    else:
        if expected_version is not None:
            return False, ["--expected-version requires --component"]
        targets = components
        check_solution = isinstance(solution, dict)

    errors: list[str] = []

    if check_solution and isinstance(solution, dict):
        sol_ver = solution.get("version", "")
        try:
            parse_semver(sol_ver)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"[solution] version {sol_ver!r}: {exc}")
        if expected_version is not None and sol_ver != expected_version:
            errors.append(f"[solution] version {sol_ver!r} != expected {expected_version!r}")
        sol_changelog = solution.get("changelog")
        if sol_changelog and not (repo_root / sol_changelog).is_file():
            errors.append(f"[solution] missing changelog: {sol_changelog}")
        for asset in solution.get("deploy_assets", []):
            if not (repo_root / asset).is_file():
                errors.append(f"[solution] missing deploy asset: {asset}")
    for comp_id, cfg in targets.items():
        versions: dict[str, str] = {}
        for vf in cfg.get("version_files", []):
            vf_path = repo_root / vf["path"]
            try:
                ver = read_version_from_file(vf_path, vf["type"])
                parse_semver(ver)
                versions[vf["path"]] = ver
            except Exception as exc:  # noqa: BLE001
                errors.append(f"[{comp_id}] {vf['path']}: {exc}")

        unique_versions = set(versions.values())
        if len(unique_versions) > 1:
            detail = ", ".join(f"{p}={v}" for p, v in versions.items())
            errors.append(f"[{comp_id}] version mismatch: {detail}")

        if expected_version is not None and versions:
            for path_str, ver in versions.items():
                if ver != expected_version:
                    errors.append(
                        f"[{comp_id}] {path_str} version {ver!r} != expected {expected_version!r}"
                    )

        changelog = cfg.get("changelog")
        if changelog and not (repo_root / changelog).is_file():
            errors.append(f"[{comp_id}] missing changelog: {changelog}")

        docker_cfg = cfg.get("docker")
        if docker_cfg:
            dockerfile = repo_root / docker_cfg["dockerfile"]
            context = repo_root / docker_cfg["context"]
            if not dockerfile.is_file():
                errors.append(f"[{comp_id}] missing Dockerfile: {docker_cfg['dockerfile']}")
            if not context.is_dir():
                errors.append(f"[{comp_id}] missing Docker context: {docker_cfg['context']}")

    return len(errors) == 0, errors


def compute_affected(
    changed_files: list[str], manifest: dict[str, Any]
) -> list[str]:
    """Compute affected component IDs from a list of changed repo-relative paths."""
    components = manifest["components"]
    all_ids = list(components.keys())

    if not changed_files:
        return []

    for path in changed_files:
        norm = path.removeprefix("./")
        if any(norm == prefix or norm.startswith(prefix) for prefix in GLOBAL_TRIGGER_PREFIXES):
            return all_ids

    directly_affected: set[str] = set()
    for path in changed_files:
        norm = path.removeprefix("./")
        for comp_id, cfg in components.items():
            comp_path = cfg["path"].rstrip("/") + "/"
            if norm.startswith(comp_path) or norm == cfg["path"].rstrip("/"):
                directly_affected.add(comp_id)

    affected = set(directly_affected)
    changed = True
    while changed:
        changed = False
        for comp_id, cfg in components.items():
            if comp_id in affected:
                continue
            deps = cfg.get("depends_on", [])
            if any(dep in affected for dep in deps):
                affected.add(comp_id)
                changed = True

    return [cid for cid in all_ids if cid in affected]


def get_changed_files_from_git(base: str, head: str, repo_root: Path) -> list[str] | None:
    """Return changed files between base and head, or None to signal all components."""
    if not base or set(base) == {"0"}:
        return None

    for diff_range in (f"{base}...{head}", f"{base}..{head}"):
        proc = subprocess.run(
            ["git", "diff", "--name-only", diff_range],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return [line.strip() for line in proc.stdout.splitlines() if line.strip()]

    return None


def build_affected_payload(
    affected_ids: list[str], manifest: dict[str, Any]
) -> dict[str, Any]:
    """Build structured JSON payload for CI matrix consumption."""
    components = manifest["components"]
    test_matrix = []
    docker_matrix = []

    for comp_id in affected_ids:
        cfg = components[comp_id]
        test_matrix.append(
            {
                "component": comp_id,
                "display_name": cfg["display_name"],
                "path": cfg["path"],
            }
        )
        docker_cfg = cfg.get("docker")
        if docker_cfg:
            build_contexts = "\n".join(
                f"{k}={v}" for k, v in docker_cfg.get("build_contexts", {}).items()
            )
            docker_matrix.append(
                {
                    "component": comp_id,
                    "name": comp_id if comp_id != "core" else "sentinel-core",
                    "context": docker_cfg["context"],
                    "dockerfile": docker_cfg["dockerfile"],
                    "image": docker_cfg["image"],
                    "build_contexts": build_contexts,
                }
            )

    return {
        "components": affected_ids,
        "has_changes": len(affected_ids) > 0,
        "test_matrix": test_matrix,
        "docker_matrix": docker_matrix,
    }


def cmd_list(args: argparse.Namespace, manifest: dict[str, Any], repo_root: Path) -> int:
    rows = []
    for comp_id, cfg in manifest["components"].items():
        version = get_component_version(cfg, repo_root)
        rows.append(
            {
                "component": comp_id,
                "display_name": cfg["display_name"],
                "version": version,
                "tag_prefix": cfg["tag_prefix"],
                "legacy_tag_prefixes": cfg.get("legacy_tag_prefixes", []),
                "path": cfg["path"],
                "depends_on": cfg.get("depends_on", []),
                "docker_image": cfg["docker"]["image"] if cfg.get("docker") else None,
            }
        )

    if args.json:
        print(json.dumps(rows, indent=2))
        return 0

    header = f"{'COMPONENT':<12} {'VERSION':<10} {'TAG_PREFIX':<14} {'PATH':<22} {'DOCKER_IMAGE'}"
    print(header)
    print("-" * len(header))
    for row in rows:
        image = row["docker_image"] or "-"
        print(
            f"{row['component']:<12} {row['version']:<10} {row['tag_prefix']:<14} "
            f"{row['path']:<22} {image}"
        )
    return 0


def cmd_check(args: argparse.Namespace, manifest: dict[str, Any], repo_root: Path) -> int:
    ok, errors = check_components(
        manifest,
        repo_root,
        component_id=args.component,
        expected_version=args.expected_version,
    )
    if not ok:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    scope = args.component or "all components"
    print(f"OK: {scope} passed release alignment checks.")
    return 0


def cmd_bump(args: argparse.Namespace, manifest: dict[str, Any], repo_root: Path) -> int:
    if args.component == "solution":
        solution = manifest.get("solution")
        if not isinstance(solution, dict):
            print("ERROR: Manifest missing 'solution' block", file=sys.stderr)
            return 1
        ok, errors = check_components(manifest, repo_root, component_id="solution")
        if not ok:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        current = solution["version"]
        new_version = compute_next_version(current, args.target)
        mode = "[dry-run] " if args.dry_run else ""
        print(f"{mode}solution: {current} -> {new_version}")
        if not args.dry_run:
            solution["version"] = new_version
            manifest_path = repo_root / "release-components.json"
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        tag_name = f"{solution['tag_prefix']}{new_version}"
        print(f"Next: update {solution['changelog']}, commit, and tag {tag_name}")
        return 0

    components = manifest["components"]
    if args.component not in components:
        print(f"ERROR: Unknown component: {args.component}", file=sys.stderr)
        return 1

    cfg = components[args.component]
    ok, errors = check_components(manifest, repo_root, component_id=args.component)
    if not ok:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    current = get_component_version(cfg, repo_root)
    new_version = compute_next_version(current, args.target)

    mode = "[dry-run] " if args.dry_run else ""
    print(f"{mode}{args.component}: {current} -> {new_version}")
    for vf in cfg["version_files"]:
        vf_path = repo_root / vf["path"]
        print(f"{mode}  update {vf['path']} ({vf['type']})")
        if not args.dry_run:
            write_version_to_file(vf_path, vf["type"], new_version)

    tag_name = f"{cfg['tag_prefix']}{new_version}"
    print(f"Next: update {cfg['changelog']}, commit, and tag {tag_name}")
    return 0


def cmd_resolve_tag(args: argparse.Namespace, manifest: dict[str, Any]) -> int:
    try:
        resolved = resolve_tag(args.tag, manifest)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(resolved))
    return 0


def cmd_affected(args: argparse.Namespace, manifest: dict[str, Any], repo_root: Path) -> int:
    changed_files = get_changed_files_from_git(args.base, args.head, repo_root)
    if changed_files is None:
        affected_ids = list(manifest["components"].keys())
    else:
        affected_ids = compute_affected(changed_files, manifest)

    payload = build_affected_payload(affected_ids, manifest)
    print(json.dumps(payload))
    return 0


def cmd_bundle_manifest(
    args: argparse.Namespace, manifest: dict[str, Any], repo_root: Path
) -> int:
    import shutil

    solution = manifest.get("solution")
    if not isinstance(solution, dict):
        print("ERROR: Manifest missing 'solution' block", file=sys.stderr)
        return 1

    sol_version = args.version or solution["version"]
    parse_semver(sol_version)
    sol_tag = f"{solution['tag_prefix']}{sol_version}"

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = repo_root / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    comp_bom: dict[str, Any] = {}
    table_rows: list[str] = []
    image_lines: list[str] = []
    asset_names: list[str] = []

    for comp_id, cfg in manifest["components"].items():
        ver = get_component_version(cfg, repo_root)
        comp_tag = f"{cfg['tag_prefix']}{ver}"
        docker_cfg = cfg.get("docker")
        docker_image = docker_cfg["image"] if docker_cfg else None
        docker_tags = [ver, sol_tag, "latest"] if docker_image else []
        comp_bom[comp_id] = {
            "display_name": cfg["display_name"],
            "version": ver,
            "tag": comp_tag,
            "docker_image": docker_image,
            "docker_tags": docker_tags,
        }
        img_col = f"`{docker_image}:{sol_tag}`" if docker_image else "Wheel / sdist attached"
        table_rows.append(
            f"| {cfg['display_name']} (`{comp_id}`) | `{ver}` | `{comp_tag}` | {img_col} |"
        )
        if docker_image:
            image_lines.append(f"- `{docker_image}:{sol_tag}` (also `:latest` and `:{ver}`)")

        for asset_rel in cfg.get("release_assets", []):
            src = repo_root / asset_rel
            if src.is_file():
                shutil.copy2(src, out_dir / src.name)
                asset_names.append(src.name)

    for deploy_rel in solution.get("deploy_assets", []):
        src = repo_root / deploy_rel
        if not src.is_file():
            print(f"ERROR: Missing deploy asset: {deploy_rel}", file=sys.stderr)
            return 1
        if src.name == "docker-compose.ghcr.yml":
            compose_text = src.read_text(encoding="utf-8")
            pinned_text = re.sub(
                r"(ghcr\.io/the-artificer-of-ciphers-llc/sentinel-[a-z0-9-]+):latest",
                rf"\1:{sol_tag}",
                compose_text,
            )
            (out_dir / src.name).write_text(pinned_text, encoding="utf-8")
            asset_names.append(src.name)
        else:
            dest_name = src.name.lstrip(".") or src.name
            shutil.copy2(src, out_dir / dest_name)
            asset_names.append(dest_name)

    bom = {
        "schema_version": 1,
        "solution_version": sol_version,
        "solution_tag": sol_tag,
        "components": comp_bom,
    }
    (out_dir / "release-bom.json").write_text(
        json.dumps(bom, indent=2) + "\n", encoding="utf-8"
    )
    asset_names.append("release-bom.json")

    notes = "\n".join(
        [
            f"# {solution['display_name']} {sol_version} (`{sol_tag}`)",
            "",
            "Unified solution release bundling all container images, `sentinel-shared` wheel/sdist packages, and pinned deployment templates.",
            "",
            "## Component Versions",
            "",
            "| Component | Version | Component Tag | Distribution |",
            "|---|---|---|---|",
            *table_rows,
            "",
            "## Container Images",
            "",
            *image_lines,
            "",
            "## Attached Assets",
            "",
            *[f"- `{name}`" for name in sorted(set(asset_names))],
            "- `sentinel_shared-<version>-py3-none-any.whl` and `.tar.gz` (when built in release CI)",
            "",
            "## Quick Deploy",
            "",
            "See the [Full Installation Walkthrough](https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/blob/main/docs/tutorial/full-install-walkthrough.md) and [How to install and run Sentinel](https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/blob/main/docs/how-to/install.md).",
            "",
        ]
    )
    (out_dir / "release-notes.md").write_text(notes, encoding="utf-8")
    print(f"Generated solution release bundle in {out_dir} for {sol_tag}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Component-scoped release manager for Sentinel of Mnemosyne."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List all releasable components and versions.")
    p_list.add_argument("--json", action="store_true", help="Output JSON.")

    p_check = sub.add_parser("check", help="Verify version alignment and component files.")
    p_check.add_argument("--component", help="Check a single component ID.")
    p_check.add_argument("--expected-version", help="Assert component matches this version.")

    p_bump = sub.add_parser("bump", help="Bump a component version across its version files.")
    p_bump.add_argument("component", help="Component ID.")
    p_bump.add_argument("target", help="major, minor, patch, or explicit X.Y.Z semver.")
    p_bump.add_argument("--dry-run", action="store_true", help="Print changes without writing.")

    p_resolve = sub.add_parser("resolve-tag", help="Resolve a git tag to component + version.")
    p_resolve.add_argument("tag", help="Git tag name (e.g. core-v0.54.3 or v0.54.3).")

    p_affected = sub.add_parser(
        "affected", help="Compute affected components between two git refs."
    )
    p_affected.add_argument("--base", required=True, help="Base git SHA/ref.")
    p_affected.add_argument("--head", required=True, help="Head git SHA/ref.")

    p_bundle = sub.add_parser(
        "bundle-manifest",
        help="Generate release-bom.json, pinned docker-compose.ghcr.yml, and release-notes.md.",
    )
    p_bundle.add_argument("--version", help="Solution version (defaults to manifest solution.version).")
    p_bundle.add_argument("--out", required=True, help="Output directory for bundle assets.")

    return parser


def main(argv: list[str] | None = None, repo_root: Path = REPO_ROOT) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manifest = load_manifest(repo_root / "release-components.json")

    if args.command == "list":
        return cmd_list(args, manifest, repo_root)
    if args.command == "check":
        return cmd_check(args, manifest, repo_root)
    if args.command == "bump":
        return cmd_bump(args, manifest, repo_root)
    if args.command == "resolve-tag":
        return cmd_resolve_tag(args, manifest)
    if args.command == "affected":
        return cmd_affected(args, manifest, repo_root)
    if args.command == "bundle-manifest":
        return cmd_bundle_manifest(args, manifest, repo_root)

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
