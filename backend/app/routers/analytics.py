"""The three explicitly approved Phase 3 read-only endpoints."""
from typing import Annotated
from datetime import datetime, timezone
from fastapi import APIRouter, Query, Request
from .foundation import read_session
from ..queries import MatchScope, BattingQuery, BowlingQuery
from ..schemas import (Response, Overview, Page, BattingRow, BowlingRow, Meta, Source, Warning, Qualification)
from ..repositories.analytics import AnalyticsRepository
from ..repositories.catalog import CatalogRepository
from ..services.policy import CORE_DEFINITION_VERSION

router = APIRouter()


def meta(request,query,session,kind=None):
    qualification=[]
    if kind == "batting":
        qualification=[Qualification(metric_id="batting."+name,unit="balls_faced",minimum=query.min_balls_faced or (300 if query.phase else 500))
                       for name in ("strike_rate","boundary_run_pct","batter_dot_pct")]
        qualification.append(Qualification(metric_id="batting.average",unit="dismissals",minimum=query.min_dismissals or 30))
    if kind == "bowling":
        qualification=[Qualification(metric_id="bowling."+name,unit="legal_balls",minimum=query.min_legal_balls or 500)
                       for name in ("economy","team_scoreless_dot_pct")]
        qualification.extend(Qualification(metric_id="bowling."+name,unit="wickets",minimum=query.min_wickets or 30)
                             for name in ("average","strike_rate"))
    return Meta(request_id=request.state.request_id,policy_version=CORE_DEFINITION_VERSION,applied_filters=query.applied(),
        qualification=qualification,sources=[Source(source_id="analytics",kind="mysql",
        label="fact_matches, fact_deliveries, fact_squads, dim_players",coverage=CatalogRepository(session).coverage(),
        verification="database_read",verified_at=datetime.now(timezone.utc))],
        warnings=[Warning(code="LIMITED_RECONCILIATION",message="Core counts and rates are verified separately; full dataset reconciliation remains incomplete."),
                  Warning(code="REGULATION_ONLY",message="Super-over deliveries are excluded. No-result scoring is retained. Team filters select fixtures involving either side.")])


@router.get("/overview",response_model=Response[Overview])
def overview(request:Request,query:Annotated[MatchScope,Query()]):
    with read_session(request) as session:
        return Response(data=AnalyticsRepository(session).overview(query),meta=meta(request,query,session))


@router.get("/batting",response_model=Response[Page[BattingRow]])
def batting(request:Request,query:Annotated[BattingQuery,Query()]):
    with read_session(request) as session:
        return Response(data=AnalyticsRepository(session).batting(query),meta=meta(request,query,session,"batting"))


@router.get("/bowling",response_model=Response[Page[BowlingRow]])
def bowling(request:Request,query:Annotated[BowlingQuery,Query()]):
    with read_session(request) as session:
        return Response(data=AnalyticsRepository(session).bowling(query),meta=meta(request,query,session,"bowling"))
