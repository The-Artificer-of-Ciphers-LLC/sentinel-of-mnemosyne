"""Health response formatting module."""

from __future__ import annotations

from typing import Any

from app.services.runtime_probe import RuntimeProbeSnapshot


def build_health_payload(
    snapshot: RuntimeProbeSnapshot,
    embedding_loaded: bool,
    profile_complete: bool = False,
    *,
    setup_report: Any = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": "ok",
        "obsidian": "ok" if snapshot.obsidian_ok else "degraded",
        "embedding_model": "loaded" if embedding_loaded else "not_loaded",
        "profile": "complete" if profile_complete else "incomplete",
    }
    if setup_report is not None:
        payload["chat_model"] = setup_report.chat.status
        payload["setup_ready"] = setup_report.ready
    return payload
