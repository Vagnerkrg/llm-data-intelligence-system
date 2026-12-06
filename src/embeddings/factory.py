import logging
import os
from typing import Optional

from src.embeddings.embedding_generator import EmbeddingGenerator
from src.embeddings.hash_embedding import HashEmbeddingGenerator

logger = logging.getLogger(__name__)

ENV_VAR_PROVIDER = "LLM_EMBEDDING_PROVIDER"

PROVIDER_HF = "hf"
PROVIDER_HASH = "hash"
PROVIDER_AUTO = "auto"

DEFAULT_MODEL_NAME = "all-MiniLM-L6-v2"


def create_embedding_generator(
    provider: Optional[str] = None, model_name: str = DEFAULT_MODEL_NAME
) -> EmbeddingGenerator:
    """
    Creates an embedding generator.

    The provider can be selected with the ``provider`` argument or
    with the ``LLM_EMBEDDING_PROVIDER`` environment variable:

    - ``"hf"``: Hugging Face sentence-transformers model. Fails
      loudly when the model cannot be loaded.
    - ``"hash"``: deterministic local fallback. No model download,
      no token, no network access.
    - ``"auto"`` (default): try Hugging Face first and fall back
      to the local hash embeddings on any failure (missing package,
      no network, rate limit, no cached model).

    The Hugging Face import is lazy: ``sentence_transformers`` is
    only imported when the ``"hf"`` provider is attempted, so the
    project starts in environments without the package installed.
    """

    selected = (
        provider or os.environ.get(ENV_VAR_PROVIDER) or PROVIDER_AUTO
    ).strip().lower()

    if selected == PROVIDER_HASH:
        return HashEmbeddingGenerator()

    if selected == PROVIDER_HF:
        from src.embeddings.local_embedding import LocalEmbeddingGenerator

        return LocalEmbeddingGenerator(model_name=model_name)

    if selected != PROVIDER_AUTO:
        raise ValueError(
            f"unknown embedding provider {selected!r}; "
            f"expected one of 'hf', 'hash', 'auto'"
        )

    try:
        from src.embeddings.local_embedding import LocalEmbeddingGenerator

        return LocalEmbeddingGenerator(model_name=model_name)
    except Exception as exc:
        logger.warning(
            "Hugging Face embeddings unavailable (%s); "
            "falling back to local hash embeddings.",
            exc,
        )

        return HashEmbeddingGenerator()
