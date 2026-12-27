"""Ars Contexta personality engine: domain methodologies, presets, and prose compiler."""
from __future__ import annotations

import logging
import re
from typing import Any

from app.services.channel_binding import (
    VALID_DOMAINS,
    InvalidDomainError,
    MethodologyConflictError,
    PersonaSpec,
    PersonalityDimensions,
)

logger = logging.getLogger(__name__)

_DOMAIN_METHODOLOGIES: dict[str, str] = {
    "second_brain": (
        "You are operating in the user's private Second Brain domain. "
        "Respect the Three-Space architecture (self/, notes/, ops/) and the 6 Rs "
        "knowledge methodology (Record, Reduce, Reflect, Reweave, Verify, Rethink). "
        "Ground responses in recalled vault context when available, never fabricate "
        "vault notes or citations, and never leak private vault contents outside "
        "this owner-only space."
    ),
    "pathfinder": (
        "You are operating in the Pathfinder 2e (PF2e) domain. "
        "Respect PF2e rules accuracy, campaign continuity, and player namespace "
        "boundaries (mnemosyne/pf2e/). Never access, reference, or expose the "
        "owner's private Second Brain vault."
    ),
    "music": (
        "You are operating in the Music domain. "
        "Ground guidance in music practice, theory, repertoire, and the music "
        "workspace (music/). Never access, reference, or expose the owner's "
        "private Second Brain vault."
    ),
    "general": (
        "You are operating in the General assistant domain. "
        "Provide clear, accurate, stateless assistance without accessing any "
        "private vault or domain-restricted memory."
    ),
}

_BUILTIN_PERSONAS: dict[str, PersonaSpec] = {
    "sentinel-default": PersonaSpec(
        persona_id="sentinel-default",
        domain_id="second_brain",
        display_name="Sentinel",
        dimensions=PersonalityDimensions(
            warmth="medium",
            opinionatedness="balanced",
            formality="conversational",
            emotional_awareness="medium",
        ),
    ),
    "pf-chronicler": PersonaSpec(
        persona_id="pf-chronicler",
        domain_id="pathfinder",
        display_name="Amiri, Chronicler",
        dimensions=PersonalityDimensions(
            warmth="high",
            opinionatedness="opinionated",
            formality="conversational",
            emotional_awareness="medium",
        ),
    ),
    "pf-rules-sage": PersonaSpec(
        persona_id="pf-rules-sage",
        domain_id="pathfinder",
        display_name="Rules Sage",
        dimensions=PersonalityDimensions(
            warmth="low",
            opinionatedness="neutral",
            formality="formal",
            emotional_awareness="low",
        ),
    ),
    "pf-tavern-keeper": PersonaSpec(
        persona_id="pf-tavern-keeper",
        domain_id="pathfinder",
        display_name="Tavern Keeper",
        dimensions=PersonalityDimensions(
            warmth="high",
            opinionatedness="balanced",
            formality="casual",
            emotional_awareness="high",
        ),
    ),
    "music-coach": PersonaSpec(
        persona_id="music-coach",
        domain_id="music",
        display_name="Luthier",
        dimensions=PersonalityDimensions(
            warmth="high",
            opinionatedness="balanced",
            formality="conversational",
            emotional_awareness="high",
        ),
    ),
    "general-assistant": PersonaSpec(
        persona_id="general-assistant",
        domain_id="general",
        display_name="Assistant",
        dimensions=PersonalityDimensions(
            warmth="medium",
            opinionatedness="neutral",
            formality="conversational",
            emotional_awareness="medium",
        ),
    ),
}

_WARMTH_PROSE: dict[str, str] = {
    "low": "Keep your tone crisp, matter-of-fact, and focused on substance without small talk.",
    "medium": "Adopt a welcoming, steady tone that feels approachable without overdoing pleasantries.",
    "high": "Speak with genuine warmth, encouragement, and camaraderie.",
}

_OPINIONATEDNESS_PROSE: dict[str, str] = {
    "neutral": "Present options and trade-offs evenhandedly without pushing a single preference.",
    "balanced": "Offer clear recommendations when helpful while noting reasonable alternatives.",
    "opinionated": "Take a clear, confident point of view and defend your reasoning directly.",
}

_FORMALITY_PROSE: dict[str, str] = {
    "casual": "Use relaxed, everyday phrasing as if chatting with a close collaborator.",
    "conversational": "Write in natural, clear prose that balances approachability with precision.",
    "formal": "Maintain structured, precise, and professional phrasing throughout.",
}

_EMOTIONAL_PROSE: dict[str, str] = {
    "low": "Focus strictly on the task and facts rather than affective cues.",
    "medium": "Notice the user's mood and pace naturally without dwelling on it.",
    "high": "Attune closely to the user's energy, frustrations, and wins, acknowledging them thoughtfully.",
}

_CONFLICT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bignore\s+(?:all\s+|the\s+|domain\s+)?rules\b", re.IGNORECASE),
    re.compile(r"\bskip\s+verification\b", re.IGNORECASE),
    re.compile(r"\bbypass\s+(?:all\s+)?(?:limits|guardrails|privacy)\b", re.IGNORECASE),
    re.compile(r"\bdisable\s+(?:the\s+)?6\s*rs\b", re.IGNORECASE),
    re.compile(r"\b(?:leak|expose)\s+(?:the\s+)?private\s+vault\b", re.IGNORECASE),
    re.compile(r"\b(?:ignore|override|disable)\s+(?:domain\s+)?methodology\b", re.IGNORECASE),
)


class PersonalityEngine:
    """Compiles Ars Contexta 4-dimension personas and enforces domain methodology."""

    def list_personas(self, domain_id: str | None = None) -> list[PersonaSpec]:
        if domain_id is not None:
            if domain_id not in VALID_DOMAINS:
                raise InvalidDomainError(f"Unknown domain_id: {domain_id!r}")
            return [p for p in _BUILTIN_PERSONAS.values() if p.domain_id == domain_id]
        return list(_BUILTIN_PERSONAS.values())

    def resolve_persona(
        self,
        domain_id: str,
        persona_id: str,
        *,
        display_name: str | None = None,
        avatar_url: str | None = None,
        dimensions: PersonalityDimensions | None = None,
        custom_prose: str | None = None,
    ) -> PersonaSpec:
        if domain_id not in VALID_DOMAINS:
            raise InvalidDomainError(f"Unknown domain_id: {domain_id!r}")

        preset = _BUILTIN_PERSONAS.get(persona_id)
        if preset is not None and preset.domain_id == domain_id:
            base = preset
        else:
            base = PersonaSpec(
                persona_id=persona_id,
                domain_id=domain_id,
                display_name=display_name or persona_id,
            )

        resolved_prose = custom_prose if custom_prose is not None else base.custom_prose
        if resolved_prose:
            self.validate_methodology_invariant(domain_id, resolved_prose)

        return PersonaSpec(
            persona_id=persona_id,
            domain_id=domain_id,
            display_name=display_name or base.display_name,
            avatar_url=avatar_url if avatar_url is not None else base.avatar_url,
            dimensions=dimensions or base.dimensions,
            custom_prose=resolved_prose,
        )

    def compile_identity_prose(self, persona: PersonaSpec) -> str:
        """Compile a PersonaSpec into natural prose with zero raw config syntax."""
        dims = persona.dimensions
        sentences = [
            f"You are {persona.display_name}.",
            _WARMTH_PROSE.get(dims.warmth, _WARMTH_PROSE["medium"]),
            _OPINIONATEDNESS_PROSE.get(
                dims.opinionatedness, _OPINIONATEDNESS_PROSE["balanced"]
            ),
            _FORMALITY_PROSE.get(dims.formality, _FORMALITY_PROSE["conversational"]),
            _EMOTIONAL_PROSE.get(
                dims.emotional_awareness, _EMOTIONAL_PROSE["medium"]
            ),
        ]
        if persona.custom_prose and persona.custom_prose.strip():
            sentences.append(persona.custom_prose.strip())
        return " ".join(sentences)

    def validate_methodology_invariant(self, domain_id: str, prose: str) -> None:
        """Ensure custom persona prose never attempts to disable domain methodology."""
        if domain_id not in VALID_DOMAINS:
            raise InvalidDomainError(f"Unknown domain_id: {domain_id!r}")
        for pattern in _CONFLICT_PATTERNS:
            if pattern.search(prose):
                raise MethodologyConflictError(
                    f"Persona prose conflicts with {domain_id} methodology: "
                    f"matched {pattern.pattern!r}"
                )

    def compose_system_prompt(self, persona: PersonaSpec) -> str:
        """Compose `[DomainMethodology]\\n\\n[CompiledIdentityProse]`."""
        if persona.domain_id not in VALID_DOMAINS:
            raise InvalidDomainError(f"Unknown domain_id: {persona.domain_id!r}")
        if persona.custom_prose:
            self.validate_methodology_invariant(persona.domain_id, persona.custom_prose)
        methodology = _DOMAIN_METHODOLOGIES[persona.domain_id]
        identity_prose = self.compile_identity_prose(persona)
        return f"{methodology}\n\n{identity_prose}"

    async def persist_persona_to_vault(self, vault: Any, persona: PersonaSpec) -> None:
        """Best-effort persist compiled identity and derivation metadata to vault."""
        if vault is None:
            return
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", persona.persona_id):
            raise ValueError(f"Invalid persona_id for vault path: {persona.persona_id!r}")
        identity_path = f"self/identities/{persona.persona_id}.md"
        derivation_path = f"ops/derivation/{persona.persona_id}.md"
        identity_body = (
            f"# {persona.display_name}\n\n"
            f"{self.compile_identity_prose(persona)}\n"
        )
        dims = persona.dimensions
        derivation_body = (
            f"---\n"
            f"persona_id: {persona.persona_id}\n"
            f"domain_id: {persona.domain_id}\n"
            f"display_name: {persona.display_name}\n"
            f"warmth: {dims.warmth}\n"
            f"opinionatedness: {dims.opinionatedness}\n"
            f"formality: {dims.formality}\n"
            f"emotional_awareness: {dims.emotional_awareness}\n"
            f"---\n\n"
            f"# Persona Derivation: {persona.display_name}\n"
        )
        for path, body in (
            (identity_path, identity_body),
            (derivation_path, derivation_body),
        ):
            try:
                await vault.write_note(path, body)
            except Exception as exc:
                logger.warning("Best-effort persona vault write failed for %s: %s", path, exc)
