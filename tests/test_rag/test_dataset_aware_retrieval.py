"""Issue #242: dataset-aware retrieval (round 2026-12-15-r2, 0.6515/0.80)."""

from src.index.vector_index import VectorIndex
from src.rag.prompt_templates import RAGPromptTemplate
from src.rag.query_engine import RAGQueryEngine, detect_dataset_filter


def _index():
    index = VectorIndex("unused.pkl")
    index.add(
        [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [0.1, 0.9]],
        [
            "Superstore overview totals",
            "Superstore Tables deficit",
            "Olist freight overview",
            "Olist late orders",
        ],
        metadata=[
            {"dataset": "Sample Superstore", "source": "products",
             "file": "superstore.csv", "title": "visão geral"},
            {"dataset": "Sample Superstore", "source": "products",
             "file": "superstore.csv", "title": "Tables"},
            {"dataset": "Olist Brazilian E-Commerce Public Dataset",
             "source": "orders", "file": "items.csv", "title": "frete"},
            {"dataset": "Olist Brazilian E-Commerce Public Dataset",
             "source": "orders", "file": "orders.csv", "title": "atraso"},
        ],
    )
    return index


def test_detect_dataset_filter_from_index_metadata():
    metadata = _index().metadata
    assert detect_dataset_filter(
        "Quais foram as vendas totais do Superstore?", metadata
    ) == "superstore"
    assert detect_dataset_filter(
        "Quanto o frete representa na Olist?", metadata
    ) == "olist"
    assert detect_dataset_filter("Como está o negócio?", metadata) is None


def test_search_metadata_contains_filters_dataset():
    results = _index().search(
        [0.0, 1.0], top_k=5, metadata_contains=("dataset", "superstore")
    )
    assert results
    assert all(
        "Superstore" in item["metadata"]["dataset"] for item in results
    )


def test_search_zero_norm_vector_scores_zero_not_nan():
    index = VectorIndex("unused.pkl")
    index.add([[0.0, 0.0]], ["doc"], metadata=[{"dataset": "X"}])
    results = index.search([1.0, 0.0], top_k=1)
    assert results[0]["score"] == 0.0


class _Embeddings:
    def generate(self, texts):
        return [[0.0, 1.0] for _ in texts]  # closest to Olist docs


class _LLM:
    def generate(self, prompt):
        return prompt


def test_named_dataset_never_retrieves_other_dataset():
    engine = RAGQueryEngine(
        embedding_generator=_Embeddings(), vector_index=_index(), llm=_LLM()
    )
    results, route, fallback = engine.retrieve(
        "Quais foram as vendas totais, o lucro total e a margem do Superstore?"
    )
    assert route["dataset_filter"] == "superstore"
    assert fallback is False
    assert results
    assert all(
        "Superstore" in item["metadata"]["dataset"] for item in results
    )


def test_aggregate_question_pins_named_dataset_overview_first():
    # Segment documents outrank the overview under hash embeddings;
    # the overview holds the totals the question asks for.
    index = VectorIndex("unused.pkl")
    index.add(
        [[0.0, 1.0], [0.1, 0.9], [1.0, 0.0]],
        [
            "Superstore West region subtotal",
            "Superstore East region subtotal",
            "Superstore overview totals",
        ],
        metadata=[
            {"dataset": "Sample Superstore", "source": "products",
             "file": "superstore.csv", "title": "região West"},
            {"dataset": "Sample Superstore", "source": "products",
             "file": "superstore.csv", "title": "região East"},
            {"dataset": "Sample Superstore", "source": "products",
             "file": "superstore.csv",
             "title": "visão geral vendas lucro"},
        ],
    )
    engine = RAGQueryEngine(
        embedding_generator=_Embeddings(), vector_index=index, llm=_LLM()
    )
    results, route, _ = engine.retrieve(
        "Quais foram as vendas totais e a margem do Superstore?",
        top_k=2,
    )
    assert route["pinned_summary"] is True
    assert results[0]["document"] == "Superstore overview totals"
    assert len(results) == 2


def test_detail_question_keeps_similarity_ranking():
    engine = RAGQueryEngine(
        embedding_generator=_Embeddings(), vector_index=_index(), llm=_LLM()
    )
    _, route, _ = engine.retrieve("vendas da região West do Superstore?")
    assert "pinned_summary" not in route


def test_context_carries_auditable_metadata():
    engine = RAGQueryEngine(
        embedding_generator=_Embeddings(), vector_index=_index(), llm=_LLM()
    )
    context = engine.build_context(engine.retrieve("vendas do Superstore?")[0])
    assert "Dataset:" in context
    assert "Sample Superstore" in context
    assert "superstore.csv" in context


def test_prompt_requires_totals_enumeration_and_both_parts():
    prompt = RAGPromptTemplate().build("ctx", "pergunta?")
    assert "segment/category subtotal" in prompt
    assert "list every item" in prompt
    assert "answer both parts" in prompt
