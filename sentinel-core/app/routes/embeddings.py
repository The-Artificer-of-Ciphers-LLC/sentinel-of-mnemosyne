"""POST /embeddings — narrow raw-embeddings passthrough (D-06, EMB-01, ADR-0009)."""
import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.errors import EmbeddingModelDriftError, EmbeddingModelUnavailable, ModelSetupError
from app.services.embedding_sidecar_index import invoke_embedder
from app.state import get_route_context

logger = logging.getLogger(__name__)

router = APIRouter()

_MAX_TEXTS = 200
_MAX_TEXT_LENGTH = 8000


class EmbeddingsRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=_MAX_TEXTS)
    purpose: Literal["document", "query", "raw"] = "raw"

    @field_validator("texts")
    @classmethod
    def _check_text_length(cls, value: list[str]) -> list[str]:
        for text in value:
            if len(text) > _MAX_TEXT_LENGTH:
                raise ValueError(f"text exceeds max length of {_MAX_TEXT_LENGTH}")
        return value


class EmbeddingsResponse(BaseModel):
    embeddings: list[list[float]]
    model: str
    dimensions: int = 0


@router.post("/embeddings", response_model=EmbeddingsResponse)
async def post_embeddings(
    body: EmbeddingsRequest, request: Request
) -> EmbeddingsResponse:
    """Thin passthrough to Core's active embedding runtime."""
    ctx = get_route_context(request)
    try:
        vectors = await invoke_embedder(ctx.embedder, body.texts, purpose=body.purpose)
    except (EmbeddingModelUnavailable, EmbeddingModelDriftError, ModelSetupError):
        raise HTTPException(status_code=503, detail="Embedding backend unavailable")

    active_emb_model = ""
    if ctx.active_model is not None and hasattr(ctx.active_model, "cached"):
        cached_emb = ctx.active_model.cached("embedding")
        if cached_emb is not None:
            active_emb_model = cached_emb.model_id
    if not active_emb_model and ctx.settings:
        active_emb_model = ctx.settings.embedding_model

    dims = len(vectors[0]) if vectors else 0
    return EmbeddingsResponse(
        embeddings=vectors,
        model=active_emb_model,
        dimensions=dims,
    )
