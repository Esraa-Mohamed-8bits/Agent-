"""Typed application errors and their mapping to HTTP responses."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import log_event

logger = logging.getLogger(__name__)


class NeurovaError(Exception):
    """Base class. `message_ar` is safe to speak/show to the end user."""

    status_code = 500
    code = "internal_error"
    message_ar = "عذرًا، حصلت مشكلة غير متوقعة. حاول تاني بعد شوية."

    def __init__(self, detail: str = "", *, message_ar: str | None = None) -> None:
        super().__init__(detail or self.code)
        self.detail = detail or self.code
        if message_ar:
            self.message_ar = message_ar


class ServiceNotConfiguredError(NeurovaError):
    status_code = 503
    code = "service_not_configured"
    message_ar = "الخدمة دي مش متاحة دلوقتي."


class ExternalServiceError(NeurovaError):
    status_code = 502
    code = "external_service_error"
    message_ar = "في مشكلة مؤقتة في خدمة خارجية، ممكن تحاول تاني بعد شوية؟"


class ActionNotAuthorizedError(NeurovaError):
    status_code = 403
    code = "action_not_authorized"
    message_ar = "مش مسموح أعمل الإجراء ده."


class NotFoundError(NeurovaError):
    status_code = 404
    code = "not_found"
    message_ar = "مش لاقي البيانات المطلوبة."


class RateLimitedError(NeurovaError):
    status_code = 429
    code = "rate_limited"
    message_ar = "طلبات كتير في وقت قصير، استنى دقيقة وحاول تاني."


def _body(code: str, detail: str, message_ar: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "detail": detail, "message_ar": message_ar}}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NeurovaError)
    async def _neurova_error(request: Request, exc: NeurovaError) -> JSONResponse:
        log_event(
            logger,
            "request_failed",
            logging.WARNING if exc.status_code < 500 else logging.ERROR,
            path=request.url.path,
            code=exc.code,
            detail=exc.detail,
        )
        return JSONResponse(
            _body(exc.code, exc.detail, exc.message_ar), status_code=exc.status_code
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "detail": exc.errors(),
                    "message_ar": "البيانات المرسلة غير صحيحة.",
                }
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error path=%s", request.url.path)
        return JSONResponse(
            _body("internal_error", "internal_error", NeurovaError.message_ar), status_code=500
        )
