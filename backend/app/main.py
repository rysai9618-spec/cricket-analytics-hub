"""Run from the repository root: python -m uvicorn backend.app.main:create_app --factory."""
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from .database import Database
from .errors import APIError, error_response
from .schemas import ErrorResponse, ErrorDetail
from .routers.foundation import router
from .routers.analytics import router as analytics_router
from .routers.explorers import router as explorers_router


def create_app(database=None) -> FastAPI:
    db = database if database is not None else Database()

    @asynccontextmanager
    async def lifespan(app):
        yield
        db.close()

    app = FastAPI(title="Cricket Analytics Hub backend foundation", version="0.1.0",
                  lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url="/api/v1/openapi.json", debug=False,
                  responses={status: {"model": ErrorResponse} for status in (404, 405, 422, 500, 503)})
    app.state.database = db

    @app.middleware("http")
    async def request_boundary(request: Request, call_next):
        request.state.request_id = uuid4().hex
        try:
            response = await call_next(request)
        except Exception:
            # Consume unexpected exceptions here so ASGI servers cannot log the
            # original exception (which might contain a secret connection URL).
            response = error_response(request, 500, "INTERNAL_ERROR", "The request could not be completed.")
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(APIError)
    async def api_error(request, error):
        return error_response(request, error.status, error.code, error.message, retryable=error.retryable)

    @app.exception_handler(RequestValidationError)
    async def invalid_query(request, error):
        known = {"season", "date_from", "date_to", "team_id", "venue_id", "result_type", "page", "page_size", "sort", "order", "represented_team_id", "phase", "innings_no", "view", "min_balls_faced", "min_dismissals", "min_legal_balls", "min_wickets", "q", "person_id", "opponent_id", "match_id"}
        details = []
        for issue in error.errors():
            field = next((str(v) for v in issue.get("loc", ()) if str(v) in known), "query")
            details.append(ErrorDetail(field=field, code="INVALID_VALUE", message="Invalid or unsupported query parameter."))
        return error_response(request, 422, "INVALID_QUERY", "The query is invalid.", details=details)

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        if error.status_code == 404:
            return error_response(request, 404, "NOT_FOUND", "The requested resource does not exist.")
        return error_response(request, error.status_code, "INVALID_QUERY", "The requested operation is not supported.")

    app.include_router(router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(explorers_router, prefix="/api/v1")
    return app
