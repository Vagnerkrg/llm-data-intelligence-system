import hashlib
import math
import re
from typing import List

from src.embeddings.embedding_generator import EmbeddingGenerator


class HashEmbeddingGenerator(EmbeddingGenerator):
    """
    Deterministic local embedding without external models.

    Fallback provider used when the Hugging Face model cannot be
    loaded (no network, no token, no cached model). It implements
    the hashing trick: each token contributes a signed weight to
    one of 384 buckets, and the resulting vector is L2-normalized.

    Same 384 dimensions as all-MiniLM-L6-v2, so vectors produced
    here are compatible with indexes built with the Hugging Face
    provider. Uses only the standard library: no model download,
    no token, no network access.
    """

    DIMENSION = 384

    _TOKEN_PATTERN = re.compile(r"\w+", re.UNICODE)

    def __init__(self, dimension: int = DIMENSION):
        """
        Initializes the fallback generator.

        Parameters:
            dimension:
                Size of the produced vectors.
        """

        self.dimension = dimension

    def generate(self, texts: List[str]) -> List[List[float]]:
        """
        Generates embeddings from text inputs.

        Parameters:
            texts:
                List of text documents.

        Returns:
            List of L2-normalized embedding vectors.
        """

        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> List[float]:
        """
        Embeds a single text with the hashing trick.
        """

        vector = [0.0] * self.dimension

        tokens = self._TOKEN_PATTERN.findall(text.lower())

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()

            index = int.from_bytes(digest[:8], "big") % self.dimension

            sign = 1.0 if digest[8] % 2 == 0 else -1.0

            vector[index] += sign

        norm = math.sqrt(sum(value * value for value in vector))

        if norm == 0.0:
            # Empty text: return a uniform unit vector instead of
            # zeros so cosine search never divides by zero.
            uniform = 1.0 / math.sqrt(self.dimension)

            return [uniform] * self.dimension

        return [value / norm for value in vector]
