# Contributing to Sentinel of Mnemosyne

Thanks for contributing.

## Ground rules

- Be respectful and constructive.
- Follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- Keep PRs focused and small.
- Update docs/tests with code changes.
- Never commit secrets or personal information (real names, personal handles, server hostnames, local filesystem paths like `/Users/...` or `/Volumes/...`, real Discord IDs, or private LAN IPs).

## Before you start

1. Search existing issues/PRs first.
2. For bugs/features, open an issue using the templates.
3. For security issues, use `SECURITY.md` (do not file public issues).

## Local setup

```bash
git clone https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne.git
cd sentinel-of-mnemosyne
cp .env.example .env
```

Run tests for any Python component with `uv`:

```bash
cd sentinel-core
uv run pytest
```

## Branch + PR workflow

1. Fork the repo.
2. Create a branch from `main`:
   - `fix/<short-name>` or `feat/<short-name>`
3. Commit with clear messages.
4. Push to your fork.
5. Open a PR to `main` using the PR template.

## PR requirements (enforced)

- PR review required
- CODEOWNERS review required
- 1 approval minimum
- Latest push must be approved
- Required checks must pass: `CI Gate`, `CodeQL`
- All review conversations resolved

Only the maintainer can merge to `main`.

## Issues

Use GitHub issue forms:

- **Bug Report** for defects (include repro steps + environment)
- **Feature Request** for improvements

Questions/discussion: GitHub Discussions.

## Documentation expectations

Documentation follows the [Diataxis](https://diataxis.fr/) framework (see [docs/index.md](docs/index.md)). If behavior changes, update relevant docs (`README.md` and `docs/`) in the same PR.

Use RFC 2606 `example.com` (or `*.example.com`) for all example domain names, RFC 5737 (`192.0.2.x`) for example IP addresses, and generic placeholders (`alice`, `<your-host>`, `<repo-root>`) in docs and test fixtures.

For module authoring and release procedures, see:
- [How to build a Sentinel module](docs/how-to/build-a-module.md)
- [How to release a Sentinel component or module](docs/how-to/release-a-module.md)

## Developer Certificate / sign-off

Not required for now.
