"""Strict, finite response contracts; no unreviewed metric can become available."""
from datetime import date, datetime, timezone
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

T = TypeVar("T")
PositiveId = Annotated[int, Field(gt=0)]
PersonId = Annotated[str, Field(pattern=r"^[a-z0-9]{8}$")]
ResultType = Literal["win", "tie", "no_result"]
SampleUnit = Literal["matches", "innings", "balls_faced", "legal_balls",
                     "dismissals", "wickets", "seasons", "venues", "runs"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, hide_input_in_errors=True)


class Sample(Model):
    unit: SampleUnit
    count: Annotated[int, Field(ge=0)]
    minimum: Annotated[int, Field(ge=0)] | None = None


class Metric(Model, Generic[T]):
    metric_id: str
    value: T | None
    unit: str
    status: Literal["available", "undefined", "insufficient_sample", "withheld"]
    reason_code: str | None
    sample: Sample
    numerator: FiniteFloat | None = None
    denominator: FiniteFloat | None = None
    source_ids: list[str] = Field(default_factory=list)
    definition_version: str

    @model_validator(mode="after")
    def enforce_status(self):
        if self.status == "available":
            if self.value is None or self.reason_code is not None:
                raise ValueError("An available metric requires a value and no failure reason.")
        elif self.value is not None or not self.reason_code:
            raise ValueError("An unavailable metric requires null and an explicit reason.")
        if self.status == "available":
            from .services.policy import RELEASED_METRICS, BLOCKED_METRICS
            if self.metric_id not in RELEASED_METRICS or self.metric_id in BLOCKED_METRICS:
                raise ValueError("Metric publication has not been verified for this definition.")
        return self


class TeamRef(Model):
    team_id: PositiveId
    name: str


class VenueRef(Model):
    venue_id: PositiveId
    name: str
    city: str | None


class PlayerRef(Model):
    person_id: PersonId
    name: str


class AppliedFilters(Model):
    season: list[int] = Field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None
    team_id: list[int] = Field(default_factory=list)
    venue_id: list[int] = Field(default_factory=list)
    represented_team_id: list[int] = Field(default_factory=list)
    opponent_id: int | None = None
    phase: list[Literal["powerplay", "middle", "death"]] = Field(default_factory=list)
    innings_no: list[int] = Field(default_factory=list)
    result_type: list[ResultType] = Field(default_factory=list)
    super_overs: Literal["exclude", "include", "only"] = "exclude"


class Coverage(Model):
    first_match_date: date | None = None
    last_match_date: date | None = None


class Source(Model):
    source_id: str
    kind: Literal["mysql", "csv", "report"]
    label: str
    snapshot_id: str | None = None
    refreshed_at: datetime | None = None
    coverage: Coverage = Field(default_factory=Coverage)
    verification: Literal["local_artifact_checked", "database_read", "reconciled", "unverified"]
    verified_at: datetime | None = None


class Qualification(Model):
    metric_id: str
    unit: SampleUnit
    minimum: Annotated[int, Field(ge=0)]


class Warning(Model):
    code: str
    message: str
    metric_ids: list[str] = Field(default_factory=list)


class Meta(Model):
    api_version: Literal["v1"] = "v1"
    policy_version: str = "phase1-proposal-unreleased"
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    request_id: str
    applied_filters: AppliedFilters = Field(default_factory=AppliedFilters)
    qualification: list[Qualification] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)


class Response(Model, Generic[T]):
    data: T
    meta: Meta


class Pagination(Model):
    page: Annotated[int, Field(ge=1)]
    page_size: Annotated[int, Field(ge=1, le=100)]
    total_items: Annotated[int, Field(ge=0)]
    total_pages: Annotated[int, Field(ge=0)]
    has_next: bool
    has_previous: bool


class Page(Model, Generic[T]):
    items: list[T]
    pagination: Pagination


class FilterOptions(Model):
    seasons: list[int]
    teams: list[TeamRef]
    venues: list[VenueRef]


class MatchRow(Model):
    match_id: Annotated[str, Field(min_length=1, max_length=12)]
    season: int
    match_date: date
    venue: VenueRef
    team1: TeamRef
    team2: TeamRef
    winner: TeamRef | None
    regulation_result: ResultType
    has_super_over: bool
    method: str | None
    margin_runs: int | None
    margin_wickets: int | None


class LiveResponse(Model):
    status: Literal["ok"] = "ok"
    api_version: Literal["v1"] = "v1"


class ReadyResponse(Model):
    status: Literal["ready"] = "ready"
    database: Literal["reachable"] = "reachable"
    reconciliation: Literal["unverified"] = "unverified"


class ErrorDetail(Model):
    field: str
    code: str
    message: str


class ErrorBody(Model):
    code: Literal["INVALID_QUERY", "NOT_FOUND", "METRIC_UNAVAILABLE",
                  "DATA_SOURCE_UNAVAILABLE", "DATA_INCONSISTENT", "INTERNAL_ERROR"]
    message: str
    request_id: str
    details: list[ErrorDetail] = Field(default_factory=list)
    retryable: bool = False


class ErrorResponse(Model):
    error: ErrorBody


class MinimumSample(Model):
    unit: SampleUnit
    minimum: Annotated[int, Field(ge=0)]


class MetricDefinition(Model):
    metric_id: str
    label: str
    unit: str
    formula: str
    population: str
    minimum_samples: list[MinimumSample] = Field(default_factory=list)
    release_status: Literal["proposed", "withheld", "verified"]
    definition_version: str = "phase1-proposal-unreleased"
    issue_ids: list[str] = Field(default_factory=list)


class KnownIssue(Model):
    issue_id: str
    summary: str
    affected_metric_ids: list[str]
    status: Literal["unresolved"] = "unresolved"


class Methodology(Model):
    definitions: list[MetricDefinition]
    issues: list[KnownIssue]


class BattingMetrics(Model):
    matches_played: Metric[float]
    innings: Metric[float]
    runs: Metric[float]
    balls_faced: Metric[float]
    dismissals: Metric[float]
    fours: Metric[float]
    sixes: Metric[float]
    average: Metric[float]
    strike_rate: Metric[float]
    boundary_run_pct: Metric[float]
    batter_dot_pct: Metric[float]


class BowlingMetrics(Model):
    matches_played: Metric[float]
    innings: Metric[float]
    legal_balls: Metric[float]
    runs_conceded: Metric[float]
    wickets: Metric[float]
    economy: Metric[float]
    average: Metric[float]
    strike_rate: Metric[float]
    team_scoreless_dot_pct: Metric[float]


class BattingRow(Model):
    player: PlayerRef
    metrics: BattingMetrics


class BowlingRow(Model):
    player: PlayerRef
    metrics: BowlingMetrics


class PhaseRow(Model):
    phase: Literal["powerplay", "middle", "death"]
    runs: Metric[float]
    legal_balls: Metric[float]
    bowler_wickets: Metric[float]
    batter_dismissals: Metric[float]
    run_rate: Metric[float]


class OverviewTotals(Model):
    matches: Metric[float]
    players_in_squads: Metric[float]
    venues: Metric[float]
    regulation_runs: Metric[float]


class SeasonRow(Model):
    season: int
    matches: Metric[float]
    regulation_runs: Metric[float]
    pooled_run_rate: Metric[float]


class Overview(Model):
    totals: OverviewTotals
    seasons: list[SeasonRow]
    phases: list[PhaseRow]


class BattingSeason(Model):
    season: int
    metrics: BattingMetrics


class BowlingSeason(Model):
    season: int
    metrics: BowlingMetrics


class BattingPhase(Model):
    phase: Literal["powerplay", "middle", "death"]
    metrics: BattingMetrics


class BowlingPhase(Model):
    phase: Literal["powerplay", "middle", "death"]
    metrics: BowlingMetrics


class AdvancedMetrics(Model):
    consistency_score: Metric[float]
    run_contribution_pct: Metric[float]


class PlayerProfile(Model):
    player: PlayerRef
    batting: BattingMetrics
    bowling: BowlingMetrics
    batting_by_season: list[BattingSeason]
    bowling_by_season: list[BowlingSeason]
    batting_by_phase: list[BattingPhase]
    bowling_by_phase: list[BowlingPhase]
    advanced: AdvancedMetrics


class PlayerComparison(Model):
    players: tuple[PlayerProfile, PlayerProfile]


class TeamMetrics(Model):
    matches: Metric[float]
    wins: Metric[float]
    losses: Metric[float]
    ties: Metric[float]
    no_results: Metric[float]
    unresolved_ties: Metric[float]
    decided_matches: Metric[float]
    win_pct: Metric[float]
    win_pct_excl_ties: Metric[float]
    regulation_runs: Metric[float]
    legal_balls: Metric[float]
    pooled_run_rate: Metric[float]


class TeamRow(Model):
    team: TeamRef
    metrics: TeamMetrics


class TeamSeason(Model):
    season: int
    metrics: TeamMetrics


class TeamRole(Model):
    role: Literal["batting_first", "chasing"]
    matches: Metric[float]
    win_pct: Metric[float]


class TeamPhases(Model):
    batting: list[PhaseRow]
    bowling: list[PhaseRow]


class TeamProfile(TeamRow):
    seasons: list[TeamSeason]
    roles: list[TeamRole]
    phases: TeamPhases


class VenueMetrics(Model):
    matches: Metric[float]
    average_first_innings_score: Metric[float]
    pooled_run_rate: Metric[float]
    chasing_win_pct: Metric[float]
    venue_index: Metric[float]
    classification: Metric[Literal["Batting-friendly", "Balanced", "Bowling-friendly"]]


class VenueRow(Model):
    venue: VenueRef
    metrics: VenueMetrics


class VenueReference(Model):
    reference_filters: AppliedFilters
    eligible_venues: int | None = None
    median_first_innings_score: FiniteFloat | None = None
    median_pooled_run_rate: FiniteFloat | None = None
    lower_index_cutoff: FiniteFloat | None = None
    upper_index_cutoff: FiniteFloat | None = None
    definition_version: str = "phase1-proposal-unreleased"
    status: Literal["withheld"] = "withheld"

    @model_validator(mode="after")
    def no_unapproved_reference_calculation(self):
        if any(getattr(self, field) is not None for field in (
            "eligible_venues", "median_first_innings_score", "median_pooled_run_rate",
            "lower_index_cutoff", "upper_index_cutoff"
        )):
            raise ValueError("Venue normalization remains withheld under M04.")
        return self


class VenueCollection(Page[VenueRow]):
    reference: VenueReference


class VenueSeason(Model):
    season: int
    metrics: VenueMetrics
    reference: VenueReference


class VenueProfile(VenueRow):
    seasons: list[VenueSeason]
    phases: list[PhaseRow]
    reference: VenueReference


class InningsScore(Model):
    innings_no: Annotated[int, Field(ge=1)]
    batting_team: TeamRef
    bowling_team: TeamRef
    runs: Metric[float]
    wickets: Metric[float]
    legal_balls: Metric[float]
    overs_display: str | None
    is_super_over: bool
    batting: list[BattingRow]
    bowling: list[BowlingRow]


class MatchDetail(MatchRow):
    toss_winner: TeamRef | None
    toss_decision: Literal["bat", "field"] | None
    regulation_innings: list[InningsScore]
    super_over_innings: list[InningsScore]
    player_of_match: PlayerRef | None = None
    player_of_match_status: Literal["source_unavailable"] = "source_unavailable"


class Insight(Model):
    title: str
    text: str
    scope: AppliedFilters
    coverage: Coverage
    metric_ids: list[str]
    source_ids: list[str]
    kind: Literal["observed_finding"] = "observed_finding"


class Insights(Model):
    items: list[Insight]
