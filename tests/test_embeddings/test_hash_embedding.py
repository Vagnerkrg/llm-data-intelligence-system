import math

import pytest

from src.embeddings.factory import (
    ENV_VAR_PROVIDER,
    create_embedding_generator,
)
from src.embeddings.hash_embedding import HashEmbeddingGenerator
from src.embeddings.local_embedding import LocalEmbeddingGenerator
from src.index.vector_index import VectorIndex


def test_hash_embedding_is_deterministic():

    generator = HashEmbeddingGenerator()

    first = generator.generate(["hello world"])[0]

    second = generator.generate(["hello world"])[0]

    assert first == second


def test_hash_embedding_has_384_dimensions():

    generator = HashEmbeddingGenerator()

    embeddings = generator.generate(["hello world", "another text"])

    assert len(embeddings) == 2

    assert all(len(embedding) == 384 for embedding in embeddings)


def test_hash_embedding_is_l2_normalized():

    generator = HashEmbeddingGenerator()

    embeddings = generator.generate(["hello world", "some other text"])

    for embedding in embeddings:
        norm = math.sqrt(sum(value * value for value in embedding))

        assert norm == pytest.approx(1.0)


def test_hash_embedding_distinguishes_texts():

    generator = HashEmbeddingGenerator()

    first, second = generator.generate(["cats and dogs", "quantum physics"])

    assert first != second


def test_hash_embedding_empty_text_is_a_valid_unit_vector():

    generator = HashEmbeddingGenerator()

    (embedding,) = generator.generate([""])

    norm = math.sqrt(sum(value * value for value in embedding))

    assert norm == pytest.approx(1.0)

    assert all(math.isfinite(value) for value in embedding)


def test_hash_embedding_works_with_vector_index():

    generator = HashEmbeddingGenerator()

    index = VectorIndex()

    documents = ["cats and dogs", "quantum physics", "cooking recipes"]

    embeddings = generator.generate(documents)

    index.add(embeddings, documents)

    query = generator.generate(["cats"])[0]

    results = index.search(query, top_k=1)

    assert len(results) == 1

    assert results[0]["document"] == "cats and dogs"


def test_factory_env_hash_returns_hash_generator(monkeypatch):

    monkeypatch.setenv(ENV_VAR_PROVIDER, "hash")

    generator = create_embedding_generator()

    assert isinstance(generator, HashEmbeddingGenerator)


def test_factory_explicit_hash_returns_hash_generator(monkeypatch):

    monkeypatch.delenv(ENV_VAR_PROVIDER, raising=False)

    generator = create_embedding_generator(provider="hash")

    assert isinstance(generator, HashEmbeddingGenerator)


def test_factory_auto_falls_back_to_hash_when_hf_is_unavailable(monkeypatch):

    monkeypatch.delenv(ENV_VAR_PROVIDER, raising=False)

    class _FailingGenerator:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("no network")

    monkeypatch.setattr(
        "src.embeddings.local_embedding.LocalEmbeddingGenerator",
        _FailingGenerator,
    )

    generator = create_embedding_generator()

    assert isinstance(generator, HashEmbeddingGenerator)


def test_factory_explicit_hf_raises_when_hf_is_unavailable(monkeypatch):

    monkeypatch.delenv(ENV_VAR_PROVIDER, raising=False)

    class _FailingGenerator:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("no network")

    monkeypatch.setattr(
        "src.embeddings.local_embedding.LocalEmbeddingGenerator",
        _FailingGenerator,
    )

    with pytest.raises(RuntimeError):
        create_embedding_generator(provider="hf")


def test_factory_unknown_provider_raises(monkeypatch):

    monkeypatch.delenv(ENV_VAR_PROVIDER, raising=False)

    with pytest.raises(ValueError):
        create_embedding_generator(provider="bogus")


def test_factory_auto_returns_a_generator(monkeypatch):

    monkeypatch.delenv(ENV_VAR_PROVIDER, raising=False)

    generator = create_embedding_generator(provider="auto")

    assert isinstance(generator, (LocalEmbeddingGenerator, HashEmbeddingGenerator))
