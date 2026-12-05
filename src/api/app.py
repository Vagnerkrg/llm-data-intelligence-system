"""FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.error_handlers import (
    api_exception_handler,
    application_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from src.api.exceptions import APIException
from src.api.routes import router
from src.api.security_headers import SecurityHeadersMiddleware
from src.core.exceptions import ApplicationException


app = FastAPI(
    title="LLM Data Intelligence System",
    version="1.29.0",
    description="Cognitive Intelligence API",
)


# V1.30 (#175): security headers on every response, success and error
# alike. User middleware wraps the exception handlers.
app.add_middleware(
    SecurityHeadersMiddleware,
)


# V1.30 (#173): register the canonical error handlers defined in V1.29.
# Every error from the real app now uses the {"error": {...}} envelope;
# Starlette resolves handlers by exception MRO, so the specific handlers
# win over the generic Exception handler.
app.add_exception_handler(
    APIException,
    api_exception_handler,
)
app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler,
)
app.add_exception_handler(
    StarletteHTTPException,
    http_exception_handler,
)
app.add_exception_handler(
    ApplicationException,
    application_exception_handler,
)
app.add_exception_handler(
    Exception,
    generic_exception_handler,
)


app.include_router(
    router,
)
