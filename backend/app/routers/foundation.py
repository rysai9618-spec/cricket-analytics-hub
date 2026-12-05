from datetime import datetime, timezone
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.exc import SQLAlchemyError

from ..errors import APIError
from ..settings import ConfigurationError
from ..schemas import (LiveResponse, ReadyResponse, Response, Meta, Source, Warning,
                       FilterOptions, Page, MatchRow, Methodology)
from ..queries import MatchScope, MatchQuery
from ..repositories.catalog import CatalogRepository
from ..services.readiness import check_readiness
from ..services.policy import methodology, BLOCKED_METRICS, EXPLORER_DEFINITION_VERSION

router = APIRouter()


def no_query(request: Request):
    if request.query_params:
        raise APIError(422, "INVALID_QUERY", "This endpoint does not accept query parameters.")


@contextmanager
def read_session(request: Request):
    try:
        with request.app.state.database.read() as session:
            yield session
    except (SQLAlchemyError, ConfigurationError, OSError):
        raise APIError(503, "DATA_SOURCE_UNAVAILABLE", "The required database source is unavailable.", retryable=True) from None


def metadata(request, query, repository):
    coverage = repository.coverage()
    return Meta(request_id=request.state.request_id, applied_filters=query.applied(),
        sources=[Source(source_id="catalog", kind="mysql", label="fact_matches, dim_teams, dim_venues",
                        coverage=coverage, verification="database_read", verified_at=datetime.now(timezone.utc))],
        warnings=[Warning(code="DATABASE_NOT_RECONCILED", message="Source reads do not establish cross-artifact reconciliation."),
                  Warning(code="METRICS_WITHHELD", message="Disputed metrics M01–M04 remain withheld.",
                          metric_ids=sorted(BLOCKED_METRICS))])


@router.get("/health/live", response_model=LiveResponse, dependencies=[Depends(no_query)])
def live():
    return LiveResponse()


@router.get("/health/ready", response_model=ReadyResponse, dependencies=[Depends(no_query)])
def ready(request: Request):
    with read_session(request) as session:
        check_readiness(session, request.app.state.database.settings.database)
    return ReadyResponse()


@router.get("/filters", response_model=Response[FilterOptions])
def filters(request: Request, query: Annotated[MatchScope, Query()]):
    with read_session(request) as session:
        repository = CatalogRepository(session)
        data = repository.filters(query)
        return Response(data=data, meta=metadata(request, query, repository))


@router.get("/matches", response_model=Response[Page[MatchRow]])
def matches(request: Request, query: Annotated[MatchQuery, Query()]):
    with read_session(request) as session:
        repository = CatalogRepository(session)
        data = repository.list_matches(query)
        return Response(data=data, meta=metadata(request, query, repository))


@router.get("/methodology", response_model=Response[Methodology], dependencies=[Depends(no_query)])
def methods(request: Request):
    return Response(data=methodology(), meta=Meta(request_id=request.state.request_id, policy_version=EXPLORER_DEFINITION_VERSION,
        sources=[Source(source_id="policy", kind="report", label="docs/metric-policy.md", verification="unverified")],
        warnings=[Warning(code="LIMITED_RECONCILIATION", message="Verified definition implementations do not establish full database reconciliation. Unreleased candidates and M01–M04 remain proposed or withheld.")]))
