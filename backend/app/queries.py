"""Endpoint-specific validated query models. Unknown parameters are forbidden."""
from datetime import date
import re
from typing import Annotated, Literal
from pydantic import Field, field_validator, model_validator
from .schemas import Model, PositiveId, PersonId, ResultType, AppliedFilters


class MatchScope(Model):
    season: list[Annotated[int, Field(ge=1, le=9999)]] = Field(default_factory=list, max_length=50)
    date_from: date | None = None
    date_to: date | None = None
    team_id: list[PositiveId] = Field(default_factory=list, max_length=50)
    venue_id: list[PositiveId] = Field(default_factory=list, max_length=50)
    result_type: list[ResultType] = Field(default_factory=list, max_length=50)

    @field_validator("date_from", "date_to", mode="before")
    @classmethod
    def iso_date_only(cls, value):
        if isinstance(value, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Use a calendar date in YYYY-MM-DD format.")
        return value

    @model_validator(mode="after")
    def normalize(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("The date range is inverted.")
        for key in ("season", "team_id", "venue_id", "result_type"):
            setattr(self, key, sorted(set(getattr(self, key))))
        return self

    def applied(self):
        return AppliedFilters.model_validate(self.model_dump(include=set(MatchScope.model_fields)))


class MatchQuery(MatchScope):
    page: Annotated[int, Field(ge=1, le=2147483647)] = 1
    page_size: Annotated[int, Field(ge=1, le=100)] = 25
    sort: Literal["match_date"] = "match_date"
    order: Literal["asc", "desc"] = "desc"


class PerformanceQuery(MatchScope):
    represented_team_id: list[PositiveId] = Field(default_factory=list, max_length=50)
    phase: list[Literal["powerplay", "middle", "death"]] = Field(default_factory=list, max_length=3)
    innings_no: list[Annotated[int, Field(ge=1, le=2)]] = Field(default_factory=list, max_length=2)
    page: Annotated[int, Field(ge=1, le=2147483647)] = 1
    page_size: Annotated[int, Field(ge=1, le=100)] = 25
    order: Literal["asc", "desc"] = "desc"
    view: Literal["volume", "qualified_rate"] = "volume"

    @model_validator(mode="after")
    def normalize_performance(self):
        for key in ("represented_team_id", "phase", "innings_no"):
            setattr(self, key, sorted(set(getattr(self, key))))
        return self

    def applied(self):
        keys = set(MatchScope.model_fields) | {"represented_team_id", "phase", "innings_no"}
        return AppliedFilters.model_validate(self.model_dump(include=keys))


class BattingQuery(PerformanceQuery):
    sort: Literal["runs", "balls_faced", "average", "strike_rate", "boundary_run_pct", "batter_dot_pct"] = "runs"
    min_balls_faced: Annotated[int, Field(ge=300)] | None = None
    min_dismissals: Annotated[int, Field(ge=30)] | None = None

    @model_validator(mode="after")
    def qualification_rules(self):
        if self.min_balls_faced is not None and self.min_balls_faced < (300 if self.phase else 500):
            raise ValueError("The qualification threshold cannot be lowered.")
        if self.view == "qualified_rate" and self.sort in {"runs", "balls_faced"}:
            raise ValueError("Qualified-rate views require a rate sort.")
        return self


class BowlingQuery(PerformanceQuery):
    sort: Literal["wickets", "legal_balls", "economy", "average", "strike_rate", "team_scoreless_dot_pct"] = "wickets"
    min_legal_balls: Annotated[int, Field(ge=500)] | None = None
    min_wickets: Annotated[int, Field(ge=30)] | None = None

    @model_validator(mode="after")
    def qualification_rules(self):
        if self.view == "qualified_rate" and self.sort in {"wickets", "legal_balls"}:
            raise ValueError("Qualified-rate views require a rate sort.")
        return self


class CollectionQuery(MatchScope):
    page: Annotated[int, Field(ge=1, le=2147483647)] = 1
    page_size: Annotated[int, Field(ge=1, le=100)] = 25
    order: Literal["asc", "desc"] = "asc"


class PlayerDirectoryQuery(CollectionQuery):
    q: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    sort: Literal["name"] = "name"

    @field_validator("q", mode="before")
    @classmethod
    def trim_search(cls, value):
        return value.strip() if isinstance(value, str) else value


class PlayerScope(MatchScope):
    represented_team_id: list[PositiveId] = Field(default_factory=list, max_length=50)
    phase: list[Literal["powerplay", "middle", "death"]] = Field(default_factory=list, max_length=3)
    innings_no: list[Annotated[int, Field(ge=1, le=2)]] = Field(default_factory=list, max_length=2)
    opponent_id: PositiveId | None = None

    @model_validator(mode="after")
    def normalize_profile(self):
        for key in ("represented_team_id", "phase", "innings_no"):
            setattr(self, key, sorted(set(getattr(self, key))))
        return self

    def applied(self):
        return AppliedFilters.model_validate(self.model_dump(include=set(PlayerScope.model_fields)))


class PlayerCompareQuery(PlayerScope):
    person_id: list[PersonId] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def distinct_players(self):
        if self.person_id[0] == self.person_id[1]:
            raise ValueError("A comparison requires two distinct people.")
        return self


class TeamQuery(CollectionQuery):
    sort: Literal["matches", "wins", "win_pct", "win_pct_excl_ties"] = "wins"
    order: Literal["asc", "desc"] = "desc"


class TeamScope(MatchScope):
    opponent_id: PositiveId | None = None

    def applied(self):
        return AppliedFilters.model_validate(self.model_dump(include=set(TeamScope.model_fields)))


class VenueQuery(CollectionQuery):
    sort: Literal["matches", "average_first_innings_score", "pooled_run_rate",
                  "chasing_win_pct", "venue_index", "classification"] = "matches"
    order: Literal["asc", "desc"] = "desc"
