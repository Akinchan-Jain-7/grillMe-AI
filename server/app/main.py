"""App factory: logging, middleware, routers and error handlers."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.config import get_settings
from app.middleware import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
    setup_logging,
)
from app.routes import (
    admin,
    auth,
    dashboard,
    interviews,
    jobs,
    matches,
    practice,
    resumes,
    system,
    users,
)
from app.services.llm import LLMError

API_PREFIX = "/api/v1"
log = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging()

    app = FastAPI(
        title="GrillMe AI API",
        description="The AI interviewer that grills you on your own resume.",
        version=__version__,
        docs_url="/docs",
        redoc_url=None,
    )

    # Middleware runs outside-in in reverse order of adding: the last added is outermost.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_prod)
    app.add_middleware(RequestContextMiddleware)

    for router in (
        system.router,
        auth.router,
        users.router,
        resumes.router,
        jobs.router,
        matches.router,
        interviews.router,
        practice.router,
        dashboard.router,
        admin.router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    @app.exception_handler(LLMError)
    async def _llm_error(_: Request, exc: LLMError) -> JSONResponse:
        log.warning("llm error", extra={"fields": {"error": str(exc)}})
        return JSONResponse(
            status_code=503,
            content={"detail": "The AI interviewer is having a moment. Please try again shortly."},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Same shape FastAPI uses, but never echo the submitted input back (it may contain
        # passwords or resume text).
        errors = [{k: v for k, v in e.items() if k not in ("input", "ctx")} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors})

    return app


app = create_app()
