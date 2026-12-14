"""P0 #241: /api/v1/ask must answer via RAG with sources, not null."""

from src.api.schemas import CreateExecutionRequest
from src.application.execution_service import ExecutionApplicationService
from src.application.intelligence_system import IntelligenceSystem
from src.core.interfaces.response import IntelligenceResponse


class FakeContext:
    execution_id = "exec-241"
    status = "completed"
    results = []
    metadata = {}


class FakeRuntime:
    observability = None

    def execute(self, query):
        return FakeContext()


class FakeIntelligence:
    def ask(self, question):
        return IntelligenceResponse(
            answer="Lucro negativo com desconto alto.",
            source="rag",
            confidence=None,
            metadata={
                "route": "rag",
                "sources": [
                    {"source": "superstore.csv", "type": "dataset", "score": 0.9}
                ],
            },
        )


def test_v1_ask_answers_with_sources_when_runtime_empty():
    service = ExecutionApplicationService(
        runtime=FakeRuntime(), intelligence_system=FakeIntelligence()
    )
    response = service.execute(CreateExecutionRequest(query="desconto?"))
    assert response.result.answer
    assert response.result.data["source"] == "rag"
    assert response.result.data["sources"][0]["source"] == "superstore.csv"


def test_public_sources_strips_document_content():
    sources = IntelligenceSystem._public_sources(
        {
            "sources": [
                {
                    "document": "conteudo interno",
                    "score": 0.8,
                    "metadata": {"source": "orders.csv", "type": "dataset"},
                }
            ]
        }
    )
    assert sources == [{"source": "orders.csv", "type": "dataset", "score": 0.8}]


def test_public_sources_empty_without_rag():
    assert IntelligenceSystem._public_sources("texto") == []
    assert IntelligenceSystem._public_sources({}) == []
