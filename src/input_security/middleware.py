"""ASGI input-security middleware (issue #94).

Runs before routing/schema validation: path, query and header limits,
body-size limit, and for JSON bodies a size limit, malformed-JSON
rejection and structural validation. Errors use the sanitized
{"error": {...}} envelope and never echo request content.
Pure ASGI (stdlib only) so it wraps the FastAPI app unchanged.
"""
from __future__ import annotations

import json
from urllib.parse import parse_qsl

from src.input_security.config import InputSecurityConfig
from src.input_security.validator import InputSecurityError, validate_value

_MESSAGES = {
    "payload_too_large": "Request payload too large",
    "malformed_json": "Request body is not valid JSON",
    "invalid_content_length": "Invalid Content-Length header",
    "path_too_long": "Request path too long",
    "too_many_query_params": "Too many query parameters",
    "query_value_too_long": "Query parameter value too long",
    "header_value_too_long": "Header value too long",
}


class InputSecurityMiddleware:
    def __init__(self, app, config: InputSecurityConfig | None = None):
        self.app = app
        self.config = config or InputSecurityConfig.from_env()

    async def _reject(self, send, status: int, code: str) -> None:
        body = json.dumps({"error": {
            "code": code,
            "message": _MESSAGES.get(code, "Invalid input"),
        }}).encode("utf-8")
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length",
                                 str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        config = self.config
        if len(scope.get("path", "")) > config.max_path_length:
            await self._reject(send, 414, "path_too_long")
            return
        query = scope.get("query_string", b"").decode("utf-8", "replace")
        params = parse_qsl(query, keep_blank_values=True)
        if len(params) > config.max_query_params:
            await self._reject(send, 400, "too_many_query_params")
            return
        if any(len(v) > config.max_query_value_length for _, v in params):
            await self._reject(send, 400, "query_value_too_long")
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in scope.get("headers", [])}
        if any(len(v) > config.max_header_value_length
               for v in headers.values()):
            await self._reject(send, 431, "header_value_too_long")
            return
        # Teto de corpo por rota: upload de planilha aceita 30 MB;
        # qualquer outra rota segue no teto geral.
        is_upload = (
            scope.get("method") == "POST"
            and scope.get("path") == "/api/v1/app/datasets")
        body_cap = (config.max_upload_body_bytes if is_upload
                    else config.max_body_bytes)
        declared = headers.get("content-length")
        if declared is not None:
            try:
                declared_len = int(declared)
            except ValueError:
                await self._reject(send, 400, "invalid_content_length")
                return
            if declared_len < 0:
                await self._reject(send, 400, "invalid_content_length")
                return
            if declared_len > body_cap:
                await self._reject(send, 413, "payload_too_large")
                return
        # Buffer the body with a hard cap (chunked bodies included).
        body = b""
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            if len(body) > body_cap:
                await self._reject(send, 413, "payload_too_large")
                return
            if not message.get("more_body"):
                break
        content_type = headers.get("content-type", "").lower()
        if body and "application/json" in content_type:
            if len(body) > config.max_json_bytes:
                await self._reject(send, 413, "payload_too_large")
                return
            try:
                decoded = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                await self._reject(send, 400, "malformed_json")
                return
            try:
                validate_value(decoded, config)
            except InputSecurityError as exc:
                await self._reject(send, 422, exc.code)
                return
        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body,
                        "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
