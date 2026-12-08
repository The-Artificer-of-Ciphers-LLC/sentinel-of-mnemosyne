"""Pathfinder foundry noun adapter for Discord :pf commands."""

from __future__ import annotations

import re

from pathfinder_command_catalog import FOUNDRY_IMPORT_MESSAGES_USAGE
from pathfinder_foundry_contract import (
    import_messages_call,
    search_foundry_call,
    summarize_foundry_call,
)

FOUNDRY_SEARCH_USAGE = (
    "Usage: `:pf foundry search <query> [--limit N] [--from YYYY-MM-DD] [--to YYYY-MM-DD]`"
)
FOUNDRY_SUMMARIZE_USAGE = (
    "Usage: `:pf foundry summarize <query|YYYY-MM-DD..YYYY-MM-DD> [--limit N]`"
)
_ISO_DATE_TOKEN_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATE_RANGE_TOKEN_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})?\.\.(\d{4}-\d{2}-\d{2})?$")
from pathfinder_types import (
    PathfinderCommand,
    PathfinderModuleCall,
    PathfinderRequest,
    PathfinderResponse,
)


async def _post_foundry_call(request: PathfinderRequest, call: PathfinderModuleCall):
    """Post one route-shaped foundry module call through the injected client."""
    return await request.sentinel_client.post_to_module(
        call.route, call.payload, request.http_client
    )


class FoundryImportMessagesCommand(PathfinderCommand):
    """Handle ``:pf foundry import-messages <inbox_dir> [--dry-run|--live] [--limit N]`` (admin-only)."""

    async def handle(self, request: PathfinderRequest) -> PathfinderResponse:
        if request.is_admin is None or not request.is_admin(request.user_id):
            return PathfinderResponse(
                kind="text",
                content="Admin only. Set SENTINEL_ADMIN_USER_IDS in your env to use this command.",
            )

        if request.verb != "import-messages":
            return PathfinderResponse(
                kind="text",
                content=FOUNDRY_IMPORT_MESSAGES_USAGE,
            )

        tokens = [t for t in request.rest.split() if t]
        if not tokens:
            return PathfinderResponse(
                kind="text",
                content=FOUNDRY_IMPORT_MESSAGES_USAGE,
            )

        inbox_dir: str | None = None
        dry_run = True
        limit_val: int | None = None

        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok == "--dry-run":
                dry_run = True
            elif tok == "--live":
                dry_run = False
            elif tok == "--limit":
                if i + 1 >= len(tokens) or not tokens[i + 1].lstrip("-").isdigit():
                    return PathfinderResponse(
                        kind="text",
                        content="Usage: `--limit N` requires an integer argument.",
                    )
                limit_val = int(tokens[i + 1])
                i += 1
            elif tok.startswith("--"):
                return PathfinderResponse(kind="text", content=f"Unknown flag `{tok}`.")
            else:
                if inbox_dir is None:
                    inbox_dir = tok
                else:
                    inbox_dir = f"{inbox_dir} {tok}"
            i += 1

        if not inbox_dir:
            return PathfinderResponse(
                kind="text",
                content=FOUNDRY_IMPORT_MESSAGES_USAGE,
            )

        result = await _post_foundry_call(
            request,
            import_messages_call(
                inbox_dir=inbox_dir,
                dry_run=dry_run,
                limit=limit_val,
            ),
        )

        if not isinstance(result, dict):
            return PathfinderResponse(
                kind="text",
                content=f"Foundry messages import returned unexpected response: {result!r}",
            )

        mode = "dry-run" if result.get("dry_run", dry_run) else "live"
        class_counts = result.get("class_counts", {}) or {}
        summary = (
            f"Foundry chat import {mode} complete.\n"
            f"Source: `{result.get('source', '?')}`\n"
            f"Report: `{result.get('note_path', '?')}`\n"
            f"Imported: {result.get('imported_count', 0)} | Invalid: {result.get('invalid_count', 0)}\n"
            f"IC: {class_counts.get('ic', 0)} | Rolls: {class_counts.get('roll', 0)} | "
            f"OOC: {class_counts.get('ooc', 0)} | System: {class_counts.get('system', 0)}"
        )
        return PathfinderResponse(kind="text", content=summary)


def _parse_foundry_query_tokens(
    tokens: list[str],
    *,
    default_limit: int,
    allow_date_range_token: bool = False,
) -> tuple[str, str | None, str | None, int] | str:
    """Parse ``<query|date-range> [--limit N] [--from YYYY-MM-DD] [--to YYYY-MM-DD]``.

    Returns ``(query, date_from, date_to, limit)`` on success, or an error/usage
    string on invalid flags.
    """
    query_parts: list[str] = []
    date_from: str | None = None
    date_to: str | None = None
    limit_val = default_limit

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--limit":
            if i + 1 >= len(tokens) or not tokens[i + 1].lstrip("-").isdigit():
                return "Usage: `--limit N` requires an integer argument."
            limit_val = int(tokens[i + 1])
            i += 1
        elif tok == "--from":
            if i + 1 >= len(tokens) or not _ISO_DATE_TOKEN_RE.match(tokens[i + 1]):
                return "Usage: `--from YYYY-MM-DD` requires an ISO date."
            date_from = tokens[i + 1]
            i += 1
        elif tok == "--to":
            if i + 1 >= len(tokens) or not _ISO_DATE_TOKEN_RE.match(tokens[i + 1]):
                return "Usage: `--to YYYY-MM-DD` requires an ISO date."
            date_to = tokens[i + 1]
            i += 1
        elif tok.startswith("--"):
            return f"Unknown flag `{tok}`."
        elif allow_date_range_token and _DATE_RANGE_TOKEN_RE.match(tok):
            m = _DATE_RANGE_TOKEN_RE.match(tok)
            assert m is not None
            if m.group(1):
                date_from = m.group(1)
            if m.group(2):
                date_to = m.group(2)
        elif allow_date_range_token and _ISO_DATE_TOKEN_RE.match(tok) and not query_parts:
            date_from = tok
            date_to = tok
        else:
            query_parts.append(tok)
        i += 1

    return (" ".join(query_parts).strip(), date_from, date_to, limit_val)


class FoundrySearchCommand(PathfinderCommand):
    """Handle ``:pf foundry search <query> [--limit N]``."""

    async def handle(self, request: PathfinderRequest) -> PathfinderResponse:
        if request.verb != "search":
            return PathfinderResponse(kind="text", content=FOUNDRY_SEARCH_USAGE)

        tokens = [t for t in request.rest.split() if t]
        if not tokens:
            return PathfinderResponse(kind="text", content=FOUNDRY_SEARCH_USAGE)

        parsed = _parse_foundry_query_tokens(tokens, default_limit=10)
        if isinstance(parsed, str):
            return PathfinderResponse(kind="text", content=parsed)

        query, date_from, date_to, limit_val = parsed
        if not query and not date_from and not date_to:
            return PathfinderResponse(kind="text", content=FOUNDRY_SEARCH_USAGE)

        result = await _post_foundry_call(
            request,
            search_foundry_call(
                query=query,
                date_from=date_from,
                date_to=date_to,
                limit=limit_val,
            ),
        )
        if not isinstance(result, dict):
            return PathfinderResponse(
                kind="text",
                content=f"Foundry search returned unexpected response: {result!r}",
            )

        hits = result.get("results") or []
        if not hits:
            return PathfinderResponse(
                kind="text",
                content="No matching Foundry chat notes found.",
            )

        lines = [
            f"Foundry chat search ({result.get('total_matches', len(hits))} match(es)):"
        ]
        for hit in hits:
            path = hit.get("path", "?")
            snippet = hit.get("snippet", "")
            lines.append(f"- `{path}` — {snippet}")
        return PathfinderResponse(kind="text", content="\n".join(lines))


class FoundrySummarizeCommand(PathfinderCommand):
    """Handle ``:pf foundry summarize <query|date-range>``."""

    async def handle(self, request: PathfinderRequest) -> PathfinderResponse:
        if request.verb != "summarize":
            return PathfinderResponse(kind="text", content=FOUNDRY_SUMMARIZE_USAGE)

        tokens = [t for t in request.rest.split() if t]
        if not tokens:
            return PathfinderResponse(kind="text", content=FOUNDRY_SUMMARIZE_USAGE)

        parsed = _parse_foundry_query_tokens(
            tokens, default_limit=20, allow_date_range_token=True
        )
        if isinstance(parsed, str):
            return PathfinderResponse(kind="text", content=parsed)

        query, date_from, date_to, limit_val = parsed
        if not query and not date_from and not date_to:
            return PathfinderResponse(kind="text", content=FOUNDRY_SUMMARIZE_USAGE)

        result = await _post_foundry_call(
            request,
            summarize_foundry_call(
                query=query,
                date_from=date_from,
                date_to=date_to,
                limit=limit_val,
            ),
        )
        if not isinstance(result, dict):
            return PathfinderResponse(
                kind="text",
                content=f"Foundry summarize returned unexpected response: {result!r}",
            )

        summary_text = result.get("summary_text") or "No matching Foundry chat notes found."
        sources = result.get("sources") or []
        if sources:
            src_lines = "\n".join(f"- `{src}`" for src in sources[:10])
            content = f"{summary_text}\nSources:\n{src_lines}"
        else:
            content = summary_text
        return PathfinderResponse(kind="text", content=content)
