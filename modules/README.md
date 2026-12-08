# Sentinel Modules

Extension modules run as standalone FastAPI containers that register with Sentinel Core (`POST /modules/register`) and serve requests via the `/modules/{name}/{path}` proxy.

## Shipped Modules

| Module | Directory | Version | Compose profile | Docs |
|---|---|---|---|---|
| Pathfinder 2e DM | `modules/pathfinder/` | `1.1.2` | `pf2e` | [Pathfinder README](pathfinder/README.md) |
| Music Lesson Tracker (Phase 48 scaffold) | `modules/music/` | `0.1.0` | `music` | [Music README](music/README.md) |

## Authoring & Releasing

- [How to build a Sentinel module](../docs/how-to/build-a-module.md) — step-by-step guide to creating a new Path B module
- [API and contracts reference](../docs/reference/api-and-contracts.md) — module registration and proxy contract
- [How to release a Sentinel component or module](../docs/how-to/release-a-module.md) — component-scoped versioning and release workflow
