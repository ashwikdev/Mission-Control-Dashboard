from __future__ import annotations

import logging
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api_models import CreateProjectRequest
from .config import APP_TITLE, APP_VERSION, CORS_ORIGINS
from .errors import ApiError, api_error_handler, error_payload
# Temporary compatibility re-exports for callers that imported helpers from
# backend.main before route extraction.
from .query_helpers import (
    SORT_SQL,
    CompletionFilter,
    EnvironmentFilter,
    PresenceFilter,
    SortFilter,
    append_date_conditions,
    build_issue_conditions,
    require_valid_date_range,
)
from .response_mappers import (
    empty_metrics,
    format_period_label,
    iso_or_none,
    json_list,
    location_object,
    metrics_from_row,
    project_summary,
)
from .route_support import database_error, resolve_project_id
from .routes import (
    ai_router,
    issues_router,
    metrics_router,
    projects_router,
    refresh_router,
    shared_router,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("crd_api")

app = FastAPI(title=APP_TITLE, version=APP_VERSION)
app.add_exception_handler(ApiError, api_error_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(shared_router)
app.include_router(metrics_router)
app.include_router(projects_router)
app.include_router(issues_router)
app.include_router(ai_router)
app.include_router(refresh_router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, error: RequestValidationError) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in item.get("loc", [])),
            "message": item.get("msg"),
        }
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=error_payload(
            "INVALID_FILTER_VALUE",
            "The request contains an invalid value.",
            details,
        ),
    )


@app.exception_handler(psycopg.Error)
async def postgres_exception_handler(_: Any, error: psycopg.Error) -> JSONResponse:
    logger.exception("Unhandled PostgreSQL error", exc_info=error)
    return JSONResponse(
        status_code=503,
        content=error_payload(
            "DATABASE_UNAVAILABLE",
            "The database operation could not be completed.",
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Any, error: Exception) -> JSONResponse:
    logger.exception("Unhandled API error", exc_info=error)
    return JSONResponse(
        status_code=500,
        content=error_payload("INTERNAL_ERROR", "An unexpected backend error occurred."),
    )
