from src.services.hybrid_query_engine import HybridQueryEngine


class FakeRouter:
    def __init__(self, route_type):

        self.route_type = route_type

    def route(self, question):

        return {"type": self.route_type}


class FakeRAGEngine:
    def query(self, question):

        return {"type": "rag", "answer": "RAG answer"}


class FakeAnalysisAgent:
    def run(self, question):

        return {"type": "analysis", "operation": "count_rows", "result": 10}


class FakeDecisionEngine:
    def decide(self, rag_result, analysis_result):

        if rag_result and analysis_result:
            return {"type": "hybrid", "answer": analysis_result}

        if analysis_result:
            return analysis_result

        return rag_result


class TestHybridQueryEngine:
    def test_analysis_route(self):

        engine = HybridQueryEngine(
            analysis_router=FakeRouter("analysis"),
            rag_engine=FakeRAGEngine(),
            analysis_agent=FakeAnalysisAgent(),
            decision_engine=FakeDecisionEngine(),
        )

        result = engine.query("Quantos produtos existem?")

        assert result["route"] == "analysis"
        assert result["result"]["type"] == "analysis"

    def test_rag_route(self):

        engine = HybridQueryEngine(
            analysis_router=FakeRouter("rag"),
            rag_engine=FakeRAGEngine(),
            analysis_agent=FakeAnalysisAgent(),
            decision_engine=FakeDecisionEngine(),
        )

        result = engine.query("Explique os produtos.")

        assert result["route"] == "rag"
        assert result["result"]["type"] == "rag"

    def test_hybrid_route(self):

        engine = HybridQueryEngine(
            analysis_router=FakeRouter("hybrid"),
            rag_engine=FakeRAGEngine(),
            analysis_agent=FakeAnalysisAgent(),
            decision_engine=FakeDecisionEngine(),
        )

        result = engine.query("Qual categoria possui mais produtos?")

        assert result["route"] == "hybrid"
        assert result["result"]["type"] == "hybrid"

    def test_unknown_route(self):

        engine = HybridQueryEngine(
            analysis_router=FakeRouter("unknown"),
            rag_engine=FakeRAGEngine(),
            analysis_agent=FakeAnalysisAgent(),
            decision_engine=FakeDecisionEngine(),
        )

        result = engine.query("???")

        assert result["route"] == "unknown"


class UnknownAnalysisAgent:
    def run(self, question):
        return {
            "type": "analysis",
            "operation": "unknown",
            "result": "Pergunta analítica não reconhecida.",
        }


class CrashingAnalysisAgent:
    def run(self, question):
        raise FileNotFoundError("data/raw/olist/olist_customers_dataset.csv")


def _engine(route_type, agent):
    return HybridQueryEngine(
        analysis_router=FakeRouter(route_type),
        rag_engine=FakeRAGEngine(),
        analysis_agent=agent,
        decision_engine=FakeDecisionEngine(),
    )


def test_analysis_unknown_falls_back_to_rag():
    # Issue #242: "quantos/total/..." questions the analysis agent does
    # not recognise must be answered from the index, not given up on.
    result = _engine("analysis", UnknownAnalysisAgent()).query(
        "Quantos pedidos foram entregues e quantos atrasaram?"
    )
    assert result["route"] == "rag"
    assert result["fallback_from"] == "analysis"
    assert result["result"]["type"] == "rag"


def test_analysis_crash_falls_back_to_rag():
    result = _engine("analysis", CrashingAnalysisAgent()).query(
        "Qual categoria tem a maior participação?"
    )
    assert result["route"] == "rag"
    assert result["result"]["type"] == "rag"


def test_hybrid_analysis_crash_keeps_rag_answer():
    result = _engine("hybrid", CrashingAnalysisAgent()).query(
        "Quais subcategorias deram prejuízo?"
    )
    assert result["route"] == "hybrid"
    assert result["result"]["type"] == "rag"
