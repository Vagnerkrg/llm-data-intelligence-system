from src.analysis.analysis_router import AnalysisRouter
from src.agents.data_analysis_agent import DataAnalysisAgent
from src.rag.query_engine import RAGQueryEngine
from src.services.decision_engine import DecisionEngine
from src.logging import AppLogger


class HybridQueryEngine:
    """
    Hybrid intelligence engine.

    Orchestrates:

    - RAG Engine
    - Data Analysis Agent
    - Decision Engine

    Responsible for selecting
    the best response strategy.
    """

    def __init__(
        self,
        analysis_router=None,
        rag_engine=None,
        analysis_agent=None,
        decision_engine=None,
    ):

        self.analysis_router = analysis_router if analysis_router else AnalysisRouter()

        self.rag_engine = rag_engine if rag_engine else RAGQueryEngine()

        self.analysis_agent = analysis_agent if analysis_agent else DataAnalysisAgent()

        self.decision_engine = decision_engine if decision_engine else DecisionEngine()

        self.logger = AppLogger(self.__class__.__name__)

    def query(self, question: str):

        self.logger.info(f"[HYBRID_QUERY] Question received: {question}")

        route = self.analysis_router.route(question)

        route_type = route.get("type")

        self.logger.info(f"[HYBRID_QUERY] Route selected: {route_type}")

        if route_type == "rag":
            self.logger.info("[HYBRID_QUERY] Executing RAG pipeline.")

            rag_result = self.rag_engine.query(question)

            return {
                "route": "rag",
                "result": self.decision_engine.decide(rag_result, None),
            }

        if route_type == "analysis":
            self.logger.info("[HYBRID_QUERY] Executing analysis pipeline.")

            analysis_result = self._run_analysis(question)

            if self._is_valid_analysis(analysis_result):
                return {
                    "route": "analysis",
                    "result": self.decision_engine.decide(None, analysis_result),
                }

            # Quality round 2026-12-15 (issue #242): numeric questions
            # ("quantos/total/media/maior...") route here, but the analysis
            # agent only recognises a few hard-coded patterns and returns
            # operation="unknown" for the rest. Without a fallback the
            # user got "Nao foi possivel processar a pergunta." even when
            # the indexed documents contained the answer. Fall back to
            # RAG instead of giving up.
            self.logger.warning(
                "[HYBRID_QUERY] Analysis unavailable; falling back to RAG."
            )

            rag_result = self.rag_engine.query(question)

            return {
                "route": "rag",
                "fallback_from": "analysis",
                "result": self.decision_engine.decide(rag_result, None),
            }

        if route_type == "hybrid":
            self.logger.info("[HYBRID_QUERY] Executing hybrid pipeline.")

            rag_result = self.rag_engine.query(question)

            # A failing analysis agent (e.g. dataset file missing on the
            # server) must not discard a usable RAG answer.
            analysis_result = self._run_analysis(question)

            decision = self.decision_engine.decide(rag_result, analysis_result)

            self.logger.info("[HYBRID_QUERY] Decision generated.")

            return {"route": "hybrid", "result": decision}

        self.logger.warning("[HYBRID_QUERY] Unknown route.")

        return {
            "route": "unknown",
            "result": {
                "type": "unknown",
                "answer": "Não foi possível processar a pergunta.",
            },
        }


    def _run_analysis(self, question: str):
        """Run the analysis agent; failure means "no analysis", not 500."""
        try:
            return self.analysis_agent.run(question)
        except Exception as error:  # noqa: BLE001 - fallback is the point
            self.logger.warning(
                f"[HYBRID_QUERY] Analysis agent failed: {error!r}"
            )
            return None

    @staticmethod
    def _is_valid_analysis(analysis_result) -> bool:
        if not isinstance(analysis_result, dict) or not analysis_result:
            return False
        return analysis_result.get("operation") != "unknown"
