"""Exactly the nine approved explorer GET routes; all data access is read-only."""
from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Query, Request, Path, Depends

from .foundation import read_session, no_query
from ..errors import APIError
from ..queries import (MatchScope, PlayerDirectoryQuery, PlayerScope, PlayerCompareQuery,
                       TeamQuery, TeamScope, VenueQuery)
from ..schemas import (Response, Page, PlayerRef, PlayerProfile, PlayerComparison,
                       TeamRow, TeamProfile, VenueCollection, VenueProfile, MatchDetail,
                       Insights, Meta, Source, Warning, Qualification, PersonId, PositiveId)
from ..repositories.catalog import CatalogRepository
from ..repositories.players import PlayerRepository
from ..repositories.teams import TeamRepository
from ..repositories.venues import VenueRepository
from ..repositories.match_detail import MatchDetailRepository
from ..services.insights import observed_insights
from ..services.policy import BLOCKED_METRICS, EXPLORER_DEFINITION_VERSION

router = APIRouter()


def metadata(request, query, session, *, kind=None, focal=False, match=False):
    qualifications = []
    if kind == "player":
        qualifications = [Qualification(metric_id="batting."+name, unit="balls_faced",
            minimum=300 if query.phase else 500) for name in ("strike_rate", "boundary_run_pct", "batter_dot_pct")]
        qualifications.append(Qualification(metric_id="batting.average", unit="dismissals", minimum=30))
        qualifications.extend(Qualification(metric_id="bowling."+name, unit="legal_balls", minimum=500)
                              for name in ("economy", "team_scoreless_dot_pct"))
        qualifications.extend(Qualification(metric_id="bowling."+name, unit="wickets", minimum=30)
                              for name in ("average", "strike_rate"))
        if not query.phase:
            qualifications.extend(Qualification(metric_id="batting."+name, unit="balls_faced", minimum=300)
                                  for name in ("strike_rate", "boundary_run_pct", "batter_dot_pct"))
    if kind == "venue":
        qualifications = [Qualification(metric_id="venue."+name, unit="matches", minimum=10)
                          for name in ("average_first_innings_score", "pooled_run_rate")]
        qualifications.append(Qualification(metric_id="phase.run_rate", unit="matches", minimum=10))
    applied = query.applied()
    if match:
        applied = applied.model_copy(update={"super_overs": "include"})
    warnings = [
        Warning(code="LIMITED_RECONCILIATION", message="Verified definitions and scoped source checks do not establish full database reconciliation."),
        Warning(code="DISPUTED_METRICS_WITHHELD", message="M01–M04 remain unresolved. No disputed metric or venue normalization is published.",
                metric_ids=sorted(BLOCKED_METRICS)),
        Warning(code="SCORECARD_POPULATION" if match else "REGULATION_ONLY",
                message=("Regulation and super-over scorecards are separate. Rates describe only recorded innings with positive denominators, not qualified career samples. Player-of-match source is unavailable."
                         if match else "Super-over deliveries are excluded. Recorded no-result scoring is retained. Fixture-team filters include either side."))]
    if focal:
        warnings.append(Warning(code="FOCAL_ENTITY_SCOPE", message="The player, franchise or venue identity in the response adds its focal restriction to all applied query filters."))
    if kind == "team":
        warnings.append(Warning(code="RECORDED_ROLES_ONLY", message="Role counts use recorded regulation innings and can exclude fixtures with missing roles. Regulation ties overlap final wins/losses when resolved; they are not disjoint outcome categories."))
    return Meta(request_id=request.state.request_id, policy_version=EXPLORER_DEFINITION_VERSION,
        applied_filters=applied, qualification=qualifications,
        sources=[Source(source_id="analytics", kind="mysql", label="fact_matches, fact_deliveries, fact_squads and canonical dimensions",
            coverage=CatalogRepository(session).coverage(), verification="database_read", verified_at=datetime.now(timezone.utc))],
        warnings=warnings)


@router.get("/players", response_model=Response[Page[PlayerRef]])
def players(request: Request, query: Annotated[PlayerDirectoryQuery, Query()]):
    with read_session(request) as session:
        return Response(data=PlayerRepository(session).directory(query), meta=metadata(request, query, session))


@router.get("/players/compare", response_model=Response[PlayerComparison])
def compare(request: Request, query: Annotated[PlayerCompareQuery, Query()]):
    with read_session(request) as session:
        repository = PlayerRepository(session)
        # Resolve both requested identities before calculating either profile.
        for person in query.person_id:
            repository.identity(person)
        profiles = tuple(repository.profile(person, query) for person in query.person_id)
        return Response(data=PlayerComparison(players=profiles), meta=metadata(request, query, session, kind="player", focal=True))


@router.get("/players/{person_id}", response_model=Response[PlayerProfile])
def player(request: Request, person_id: Annotated[PersonId, Path()], query: Annotated[PlayerScope, Query()]):
    with read_session(request) as session:
        return Response(data=PlayerRepository(session).profile(person_id, query),
                        meta=metadata(request, query, session, kind="player", focal=True))


@router.get("/teams", response_model=Response[Page[TeamRow]])
def teams(request: Request, query: Annotated[TeamQuery, Query()]):
    if query.sort in {"win_pct", "win_pct_excl_ties"}:
        raise APIError(422, "METRIC_UNAVAILABLE", "Team outcome percentages remain withheld.")
    with read_session(request) as session:
        return Response(data=TeamRepository(session).collection(query), meta=metadata(request, query, session))


@router.get("/teams/{team_id}", response_model=Response[TeamProfile])
def team(request: Request, team_id: Annotated[PositiveId, Path()], query: Annotated[TeamScope, Query()]):
    with read_session(request) as session:
        return Response(data=TeamRepository(session).profile(team_id, query), meta=metadata(request, query, session, kind="team", focal=True))


@router.get("/venues", response_model=Response[VenueCollection])
def venues(request: Request, query: Annotated[VenueQuery, Query()]):
    if query.sort in {"chasing_win_pct", "venue_index", "classification"}:
        raise APIError(422, "METRIC_UNAVAILABLE", "Venue outcome rates and normalization remain withheld.")
    with read_session(request) as session:
        return Response(data=VenueRepository(session).collection(query), meta=metadata(request, query, session, kind="venue"))


@router.get("/venues/{venue_id}", response_model=Response[VenueProfile])
def venue(request: Request, venue_id: Annotated[PositiveId, Path()], query: Annotated[MatchScope, Query()]):
    with read_session(request) as session:
        return Response(data=VenueRepository(session).profile(venue_id, query), meta=metadata(request, query, session, kind="venue", focal=True))


@router.get("/matches/{match_id}", response_model=Response[MatchDetail], dependencies=[Depends(no_query)])
def match(request: Request, match_id: Annotated[str, Path(min_length=1, max_length=12)]):
    with read_session(request) as session:
        return Response(data=MatchDetailRepository(session).detail(match_id), meta=metadata(request, MatchScope(), session, match=True))


@router.get("/insights", response_model=Response[Insights])
def insights(request: Request, query: Annotated[MatchScope, Query()]):
    with read_session(request) as session:
        return Response(data=observed_insights(session, query), meta=metadata(request, query, session))
