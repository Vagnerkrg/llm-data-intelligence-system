"""API routes."""

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Request,
    status,
)

from src.api.auth import (
    require_account_key_or_session,
    session_user_from_request,
    require_execute_scope,
    require_execute_scope_or_session,
    verify_api_key,
)
from src.api.rate_limit import (
    check_rate_limit,
    check_rate_limit_or_session,
)
from src.api.dependencies import (
    get_client_learning_store,
    get_cognitive_state_service,
    get_execution_service,
    get_execution_trace_service,
    get_intelligence_system,
    get_learning_evolution_service,
    get_memory_knowledge_service,
    get_user_auth_store,
)
from src.api.schemas import (
    APIErrorResponse,
    AnswerResponse,
    CognitiveStateResponse,
    CreateExecutionRequest,
    ExecutionResponse,
    ExecutionTraceResponse,
    EvolutionResponse,
    KnowledgeResponse,
    LearningResponse,
    MemoryResponse,
    QuestionRequest,
)
from src.application.cognitive_state_service import (
    CognitiveStateApplicationService,
)
from src.application.execution_service import (
    ExecutionApplicationService,
)
from src.application.execution_trace_service import (
    ExecutionTraceApplicationService,
)
from src.application.intelligence_system import (
    IntelligenceSystem,
)
from src.application.learning_evolution_service import (
    LearningEvolutionApplicationService,
)
from src.application.memory_knowledge_service import (
    MemoryKnowledgeApplicationService,
)


router = APIRouter()


# ---------------------------------------------------------------------------
# Legacy API
# ---------------------------------------------------------------------------


@router.post(
    "/ask",
    response_model=AnswerResponse,
)
def ask_question(
    request: QuestionRequest,
    system: IntelligenceSystem = Depends(
        get_intelligence_system,
    ),
) -> AnswerResponse:
    """Legacy /ask endpoint preserved for backward compatibility."""
    response = system.ask(
        request.question,
    )

    return AnswerResponse(
        answer=response.answer,
        source=response.source,
        confidence=response.confidence,
        metadata=response.metadata,
    )


# ---------------------------------------------------------------------------
# V1 Execution API
# ---------------------------------------------------------------------------


@router.post(
    "/api/v1/ask",
    response_model=ExecutionResponse,
    dependencies=[
        Depends(
            require_execute_scope_or_session,
        ),
        Depends(
            check_rate_limit_or_session,
        ),
    ],
    responses={
        400: {
            "model": APIErrorResponse,
            "description": "Invalid request.",
        },
        403: {
            "model": APIErrorResponse,
            "description": "Forbidden: the API key lacks the execute scope.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Request validation failed.",
        },
        500: {
            "model": APIErrorResponse,
            "description": "Execution or internal error.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Service unavailable.",
        },
        504: {
            "model": APIErrorResponse,
            "description": "Execution timeout.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Execute a cognitive request",
    tags=["execution"],
)
def execute(
    http_request: Request,
    request: CreateExecutionRequest,
    service: ExecutionApplicationService = Depends(
        get_execution_service,
    ),
    learning_store=Depends(
        get_client_learning_store,
    ),
    auth_store=Depends(
        get_user_auth_store,
    ),
    x_account_id: str | None = Header(default=None),
    x_client_context: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> ExecutionResponse:
    """Execute a query through the public Execution API contract.

    Gaps #346: com X-Account-Id + X-Client-Context
    (personal|corporate), a pergunta e enriquecida apenas com o
    aprendizado isolado daquela conta/contexto (e registrada como
    frequente, se houver consentimento). Sem os cabecalhos, o
    comportamento e o anterior, sem aprendizado. Um cabecalho sem o
    outro, ou contexto invalido, falha fechado (422) em vez de
    adivinhar a base de alguem.
    """
    # Demonstracao: pergunta com sessao da propria conta conta no
    # limite de 30; chave de API/legado nao e afetado.
    from src.user_auth.store import (
        AuthStoreUnavailable,
        DemoLimitExceeded,
    )

    session_user = session_user_from_request(http_request)
    demo_account = None
    if session_user is not None and (
            not x_account_id
            or x_account_id == session_user.get("account")):
        demo_account = session_user.get("account")
        try:
            auth_store.check_demo(demo_account, "question")
        except DemoLimitExceeded as exc:
            raise HTTPException(
                status_code=403,
                detail={"error": exc.code,
                        "message": exc.message}) from None
        except AuthStoreUnavailable:
            raise HTTPException(
                status_code=503,
                detail={"error": "SERVICE_UNAVAILABLE",
                        "message": "Service unavailable."}) from None

    def _consume_demo(response):
        if demo_account:
            try:
                status_demo = auth_store.consume_question(demo_account)
            except DemoLimitExceeded as exc:
                raise HTTPException(
                    status_code=403,
                    detail={"error": exc.code,
                            "message": exc.message}) from None
            except AuthStoreUnavailable:
                raise HTTPException(
                    status_code=503,
                    detail={"error": "SERVICE_UNAVAILABLE",
                            "message": "Service unavailable."}) from None
            if status_demo is not None:
                response.metadata.values["demo"] = status_demo
        return response

    if bool(x_account_id) != bool(x_client_context):
        raise HTTPException(
            status_code=422,
            detail={
                "error": "VALIDATION_ERROR",
                "message": (
                    "X-Account-Id and X-Client-Context "
                    "must be sent together."
                ),
            },
        )
    if not x_account_id:
        return _consume_demo(service.execute(request))
    # Gaps #346: conta declarada exige a chave da propria conta
    # (quando chaves por conta estao configuradas).
    require_account_key_or_session(x_account_id, x_api_key,
                                   http_request)
    try:
        enriched = learning_store.enrich_question(
            x_account_id, x_client_context, request.query)
        recorded = learning_store.record_question(
            x_account_id, x_client_context, request.query)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR",
                    "message": str(exc)},
        ) from exc
    response = service.execute(
        request.model_copy(update={"query": enriched["question"]}))
    _consume_demo(response)
    response.metadata.values["client_learning"] = {
        "context": x_client_context,
        "consent": enriched["consent"],
        "applied": enriched["applied"],
        "recorded": bool(recorded.get("recorded")),
    }
    return response


@router.get(
    "/api/v1/executions/{execution_id}",
    response_model=ExecutionResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Execution trace unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get execution status and result",
    tags=["execution"],
)
def get_execution(
    execution_id: str,
    service: ExecutionTraceApplicationService = Depends(
        get_execution_trace_service,
    ),
) -> ExecutionResponse:
    """Return a public execution representation."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_execution(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "EXECUTION_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "TRACE_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


@router.get(
    "/api/v1/executions/{execution_id}/trace",
    response_model=ExecutionTraceResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution or trace not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Execution trace unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get complete execution trace",
    tags=["execution"],
)
def get_execution_trace(
    execution_id: str,
    service: ExecutionTraceApplicationService = Depends(
        get_execution_trace_service,
    ),
) -> ExecutionTraceResponse:
    """Return the complete public execution trace."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_trace(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "TRACE_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "TRACE_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


# ---------------------------------------------------------------------------
# Cognitive State API
# ---------------------------------------------------------------------------


@router.get(
    "/api/v1/executions/{execution_id}/cognitive-state",
    response_model=CognitiveStateResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Cognitive state unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get cognitive execution state",
    tags=["cognitive"],
)
def get_cognitive_state(
    execution_id: str,
    service: CognitiveStateApplicationService = Depends(
        get_cognitive_state_service,
    ),
) -> CognitiveStateResponse:
    """Return the consolidated public cognitive state."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_state(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "EXECUTION_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "COGNITIVE_STATE_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


# ---------------------------------------------------------------------------
# Memory & Knowledge API
# ---------------------------------------------------------------------------


@router.get(
    "/api/v1/executions/{execution_id}/memory",
    response_model=MemoryResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Memory service unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get execution memory observations",
    tags=["memory"],
)
def get_execution_memory(
    execution_id: str,
    service: MemoryKnowledgeApplicationService = Depends(
        get_memory_knowledge_service,
    ),
) -> MemoryResponse:
    """Return public Memory observations for an execution."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_memory(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "EXECUTION_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "MEMORY_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


@router.get(
    "/api/v1/executions/{execution_id}/knowledge",
    response_model=KnowledgeResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Knowledge service unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get execution knowledge observations",
    tags=["knowledge"],
)
def get_execution_knowledge(
    execution_id: str,
    service: MemoryKnowledgeApplicationService = Depends(
        get_memory_knowledge_service,
    ),
) -> KnowledgeResponse:
    """Return public Knowledge observations for an execution."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_knowledge(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "EXECUTION_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "KNOWLEDGE_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


# ---------------------------------------------------------------------------
# Learning & Evolution API
# ---------------------------------------------------------------------------


@router.get(
    "/api/v1/executions/{execution_id}/learning",
    response_model=LearningResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Learning service unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get execution learning state",
    tags=["learning"],
)
def get_execution_learning(
    execution_id: str,
    service: LearningEvolutionApplicationService = Depends(
        get_learning_evolution_service,
    ),
) -> LearningResponse:
    """Return public Cognitive Learning observations."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_learning(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "EXECUTION_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "LEARNING_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


@router.get(
    "/api/v1/executions/{execution_id}/evolution",
    response_model=EvolutionResponse,
    dependencies=[
        Depends(
            verify_api_key,
        ),
        Depends(
            check_rate_limit,
        ),
    ],
    responses={
        404: {
            "model": APIErrorResponse,
            "description": "Execution not found.",
        },
        422: {
            "model": APIErrorResponse,
            "description": "Invalid execution identifier.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Evolution service unavailable.",
        },
    },
    status_code=status.HTTP_200_OK,
    summary="Get execution evolution state",
    tags=["evolution"],
)
def get_execution_evolution(
    execution_id: str,
    service: LearningEvolutionApplicationService = Depends(
        get_learning_evolution_service,
    ),
) -> EvolutionResponse:
    """Return public Autonomous Evolution observations."""
    _validate_execution_id(
        execution_id,
    )

    try:
        return service.get_evolution(
            execution_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "EXECUTION_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "EVOLUTION_UNAVAILABLE",
                "message": str(exc),
            },
        ) from exc


def _validate_execution_id(
    execution_id: str,
) -> None:
    """Validate the public execution identifier."""
    if not execution_id.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": "INVALID_EXECUTION_ID",
                "message": "execution_id must not be empty.",
            },
        )
