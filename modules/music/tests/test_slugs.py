"""Unit tests for deterministic piece/title slugging (LOG-07)."""
import pytest

from app.slugs import slugify


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Clair de Lune", "clair-de-lune"),
        ("Bach Cello Suite No. 1 (G Major)", "bach-cello-suite-no-1-g-major"),
        ("  Acoustic   Guitar  ", "acoustic-guitar"),
        ("Café_de_Flore", "cafe-de-flore"),
        ("Etude Op. 10, No. 3", "etude-op-10-no-3"),
        ("12-Bar Blues", "12-bar-blues"),
    ],
)
def test_slugify_normalizes_deterministically(raw: str, expected: str) -> None:
    assert slugify(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "---", "!!!???", "🎵🎶"])
def test_slugify_rejects_empty_slug(raw: str) -> None:
    with pytest.raises(ValueError):
        slugify(raw)
