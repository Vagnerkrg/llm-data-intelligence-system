import re
import unicodedata

from src.embeddings.factory import create_embedding_generator
from src.index.vector_index import VectorIndex
from src.llm.llm_factory import LLMFactory
from src.rag.prompt_templates import RAGPromptTemplate
from src.query.query_router import QueryRouter
from src.evaluation.rag_metrics import RAGMetrics
from src.evaluation.metrics_logger import MetricsLogger

# Words that appear in dataset names but do not identify one dataset.
_GENERIC_DATASET_TOKENS = {
    "dataset", "public", "publico", "teste", "test", "sample",
    "brazilian", "commerce", "dados", "ensino", "kaggle", "tableau",
    "chen", "pergunta", "online",
}


def _normalize(text):
    text = unicodedata.normalize("NFKD", str(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def detect_dataset_filter(question, metadata):
    """Return a metadata substring identifying the dataset named in the
    question, or None.

    Generic by design: it scans the ``dataset`` values actually present
    in the index and looks for a distinctive token of one of them in the
    question ("Superstore", "Olist", "CloudWalk", "UCI"...). A dataset
    loaded tomorrow is recognised without code changes. Measured need
    (issue #242, round 2026-12-15-r2, mean 0.6515 vs target 0.80):
    questions naming a dataset retrieved documents from other datasets,
    and the overview document holding the totals fell outside top-3.
    """
    normalized_question = _normalize(question)
    question_tokens = set(re.findall(r"[a-z0-9]+", normalized_question))

    best = None
    seen = set()
    for item in metadata or []:
        dataset = str((item or {}).get("dataset", "")).strip()
        if not dataset or dataset in seen:
            continue
        seen.add(dataset)
        for token in re.findall(r"[a-z0-9]+", _normalize(dataset)):
            if len(token) < 3 or token in _GENERIC_DATASET_TOKENS:
                continue
            if token in question_tokens:
                # Prefer the longest (most distinctive) matching token.
                if best is None or len(token) > len(best):
                    best = token
    return best


# Aggregate questions ("vendas totais", "quanto o frete representa")
# are answered by the dataset overview document, but hash-embedding
# ranking put segment documents (regions, categories) above it and
# outside top-5 in the 2026-12-19 rerun (superstore-totals and
# olist-freight stayed wrong even with the dataset filter). Pinning
# the overview of the *named* dataset first is deterministic and
# generic: it keys off the summary titles the index already carries
# ("visão geral ...", "subcategorias deficitárias ..."), never off a
# specific dataset or question.
_AGGREGATE_TOKENS = {
    "total", "totais", "geral", "representa", "margem", "percentual",
}
_DEFICIT_TOKENS = {
    "prejuizo", "deficitaria", "deficitarias", "deficitarios", "perda",
    "perdas",
}


def _pinned_titles(question):
    tokens = set(re.findall(r"[a-z0-9]+", _normalize(question)))
    pins = []
    if tokens & _AGGREGATE_TOKENS:
        pins.append("visao geral")
    if tokens & _DEFICIT_TOKENS:
        pins.append("deficit")
    return pins


class RAGQueryEngine:
    """
    Retrieval Augmented Generation query engine.

    Pipeline: question -> dataset/domain filter -> vector search ->
    fallback search -> context with auditable metadata -> prompt -> LLM.
    """

    def __init__(
        self,
        vector_index_path="models/vector_index.pkl",
        embedding_generator=None,
        vector_index=None,
        llm=None,
    ):
        self.embedding_generator = (
            embedding_generator
            if embedding_generator
            else create_embedding_generator()
        )

        if vector_index is not None:
            self.vector_index = vector_index
        else:
            self.vector_index = VectorIndex(vector_index_path)
            self.vector_index.load()

        self.llm = llm if llm is not None else LLMFactory.create()
        self.prompt_template = RAGPromptTemplate()
        self.router = QueryRouter()
        self.metrics = RAGMetrics()
        self.metrics_logger = MetricsLogger()

    def retrieve(self, question, top_k=5, min_score=0.40):
        route = self.router.route(question)
        embedding = self.embedding_generator.generate([question])[0]

        # A question that names its dataset must only retrieve that
        # dataset's documents. Hash-embedding scores are low in absolute
        # terms, so a low score inside the right dataset still beats a
        # higher score from the wrong one; only an empty result falls
        # back to the unfiltered search.
        dataset_filter = detect_dataset_filter(
            question, getattr(self.vector_index, "metadata", [])
        )
        if dataset_filter:
            results = self.vector_index.search(
                embedding,
                top_k=top_k,
                metadata_contains=("dataset", dataset_filter),
            )
            if results:
                route = {**route, "dataset_filter": dataset_filter}
                pinned = self._pin_summary_documents(
                    question, dataset_filter, results, top_k
                )
                if pinned is not results:
                    route = {**route, "pinned_summary": True}
                return pinned, route, False

        source = route["domain"] if route["domain"] != "general" else None
        results = self.vector_index.search(embedding, top_k=top_k, source=source)

        fallback_used = False
        if not results or results[0]["score"] < min_score:
            fallback = self.vector_index.search(embedding, top_k=top_k)
            if fallback:
                results = fallback
                fallback_used = True

        return results, route, fallback_used

    def _pin_summary_documents(self, question, dataset_filter, results, top_k):
        """Put the named dataset's overview/deficit summary first.

        Only inside the dataset the question named, and only for
        aggregate/deficit intent, so ordinary detail questions keep
        pure similarity ranking. The pinned document keeps its real
        similarity score when it was already retrieved; when it fell
        outside top-k it enters with score 0.0 and the route records
        the pin, so the context stays auditable.
        """
        pins = _pinned_titles(question)
        if not pins:
            return results
        metadata = getattr(self.vector_index, "metadata", []) or []
        documents = getattr(self.vector_index, "documents", []) or []
        pinned = []
        for needle in pins:
            for index, item in enumerate(metadata):
                item = item or {}
                if dataset_filter not in _normalize(item.get("dataset", "")):
                    continue
                if needle not in _normalize(item.get("title", "")):
                    continue
                if index >= len(documents):
                    continue
                pinned.append(
                    {
                        "document": documents[index],
                        "metadata": item,
                        "score": 0.0,
                    }
                )
                break
        if not pinned:
            return results
        pinned_texts = {item["document"] for item in pinned}
        rest = []
        for item in results:
            if item["document"] in pinned_texts:
                for pin in pinned:
                    if pin["document"] == item["document"]:
                        pin["score"] = item.get("score", 0.0)
                continue
            rest.append(item)
        return (pinned + rest)[:top_k]

    def build_context(self, results):
        """Structured context with auditable metadata.

        Dataset/file/title are included so the model can tell a dataset
        total from a segment subtotal and cite where a number came from;
        dropping them was part of the measured quality failure.
        """
        contexts = []
        for index, item in enumerate(results, start=1):
            metadata = item.get("metadata", {}) or {}
            contexts.append(
                f"""
Document {index}

Dataset:
{metadata.get("dataset", "unknown")}

File:
{metadata.get("file", "unknown")}

Title:
{metadata.get("title", "unknown")}

Source:
{metadata.get("source", "unknown")}

Type:
{metadata.get("type", "unknown")}

Similarity Score:
{item.get("score", 0):.4f}

Content:
{item["document"]}
"""
            )
        return "\n\n".join(contexts)

    def query(self, question, top_k=5):
        # top_k=5 (was 3): aggregate questions need the overview document
        # plus the detail documents (e.g. every deficit subcategory, or
        # overall freight share plus the top category) in one context.
        results, route, fallback_used = self.retrieve(question, top_k)
        context = self.build_context(results)
        prompt = self.prompt_template.build(context, question)
        answer = self.llm.generate(prompt)
        metrics = self.metrics.evaluate(question, route, results, fallback_used)
        self.metrics_logger.log(metrics)
        return {
            "answer": answer,
            "route": route,
            "sources": results,
            "metrics": metrics,
        }
