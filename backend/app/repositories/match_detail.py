"""Recorded match metadata and separate innings scorecards; no award inference."""
from types import SimpleNamespace
from sqlalchemy import table, column, select, func, bindparam

from .catalog import matches, teams, venues
from .analytics import d, AnalyticsRepository
from .teams import validate_fixtures
from ..errors import APIError
from ..schemas import MatchDetail, TeamRef, VenueRef, InningsScore
from ..services.metrics import count
from ..services.policy import SCORECARD_DEFINITION_VERSION

match_source = table("fact_matches", *[column(key) for key in matches.c.keys()],
                     column("toss_winner_id"), column("toss_decision"))


def scorecard_version(metric):
    return type(metric).model_validate(metric.model_dump() | {"definition_version": SCORECARD_DEFINITION_VERSION})


class MatchDetailRepository:
    def __init__(self, session):
        self.session = session

    def detail(self, match_id):
        params = {"recorded_match": match_id}
        selected = select(match_source).where(match_source.c.match_id == bindparam("recorded_match")).cte("detail_match")
        rows = self.session.select(select(selected), params)
        if not rows:
            raise APIError(404, "NOT_FOUND", "The requested match does not exist.")
        record = rows[0]
        validate_fixtures(self.session, selected, params)
        ids = {record["team1_id"], record["team2_id"]}
        if record["toss_winner_id"] is not None:
            if record["toss_winner_id"] not in ids:
                raise APIError(503, "DATA_INCONSISTENT", "The recorded toss winner is not a fixture participant.")
        team_rows = self.session.select(select(teams).where(teams.c.team_id.in_(bindparam("team_ids", expanding=True))), {"team_ids": sorted(ids)})
        names = {row["team_id"]: TeamRef(team_id=row["team_id"], name=row["team_name"]) for row in team_rows}
        ground = self.session.select(select(venues).where(venues.c.venue_id == bindparam("venue")), {"venue": record["venue_id"]})
        if set(names) != ids or len(ground) != 1:
            raise APIError(503, "DATA_INCONSISTENT", "Required match identities could not be reconciled.")
        if record["toss_decision"] not in {None, "bat", "field"}:
            raise APIError(503, "DATA_INCONSISTENT", "The recorded toss decision is unsupported.")
        tallies = self.session.select(select(d.c.innings_no, d.c.is_super_over,
            func.min(d.c.batting_team_id).label("batting_team"), func.max(d.c.batting_team_id).label("batting_max"),
            func.min(d.c.bowling_team_id).label("bowling_team"), func.max(d.c.bowling_team_id).label("bowling_max"),
            func.sum(d.c.runs_total).label("runs"), func.sum(d.c.is_legal_delivery).label("balls"),
            func.sum(d.c.is_batter_dismissal).label("wickets"))
            .where(d.c.match_id == bindparam("recorded_match"))
            .group_by(d.c.innings_no, d.c.is_super_over).order_by(d.c.innings_no, d.c.is_super_over), params)
        if len({r["innings_no"] for r in tallies}) != len(tallies) or bool(any(r["is_super_over"] for r in tallies)) != bool(record["has_super_over"]):
            raise APIError(503, "DATA_INCONSISTENT", "Recorded super-over flags could not be reconciled.")
        result = {False: [], True: []}
        repository = AnalyticsRepository(self.session)
        for row in tallies:
            if row["batting_team"] != row["batting_max"] or row["bowling_team"] != row["bowling_max"]:
                raise APIError(503, "DATA_INCONSISTENT", "An innings has ambiguous participating teams.")
            inning_params = params | {"scorecard_innings": int(row["innings_no"]), "scorecard_super": int(row["is_super_over"])}
            population = select(d).where(d.c.match_id == bindparam("recorded_match"),
                d.c.innings_no == bindparam("scorecard_innings"), d.c.is_super_over == bindparam("scorecard_super")).cte("scorecard_deliveries")
            options = dict(represented_team_id=[], phase=[], page=1, page_size=100, order="desc", view="volume",
                           min_balls_faced=1, min_dismissals=1, min_legal_balls=1, min_wickets=1)
            batting = repository.batting_from_population(selected, population, inning_params,
                                                         SimpleNamespace(**options, sort="runs"))
            bowling = repository.bowling_from_population(selected, population, inning_params,
                                                         SimpleNamespace(**options, sort="wickets"))
            if batting.pagination.has_next or bowling.pagination.has_next:
                raise APIError(503, "DATA_INCONSISTENT", "The complete recorded scorecard exceeds the supported participant bound.")
            for player in batting.items + bowling.items:
                if player.metrics.matches_played.value != 1:
                    raise APIError(503, "DATA_INCONSISTENT", "A scorecard participant has no matching squad record.")
                player.metrics = type(player.metrics)(**{key: scorecard_version(metric)
                    for key, metric in player.metrics})
            balls = int(row["balls"])
            sample = int(row["innings_no"])
            result[bool(row["is_super_over"])].append(InningsScore(innings_no=sample,
                batting_team=names[row["batting_team"]], bowling_team=names[row["bowling_team"]],
                runs=scorecard_version(count("match.innings_runs", int(row["runs"]), balls, "legal_balls", "runs")),
                wickets=scorecard_version(count("match.team_wickets", int(row["wickets"]), balls, "legal_balls", "dismissals")),
                legal_balls=scorecard_version(count("match.legal_balls", balls, balls, "legal_balls", "balls")),
                overs_display=f"{balls//6}.{balls%6}", is_super_over=bool(row["is_super_over"]),
                batting=batting.items, bowling=bowling.items))
        venue = ground[0]
        return MatchDetail(match_id=record["match_id"], season=record["season"], match_date=record["match_date"],
            venue=VenueRef(venue_id=venue["venue_id"], name=venue["venue_name"], city=venue["city"]),
            team1=names[record["team1_id"]], team2=names[record["team2_id"]],
            winner=names[record["winner_id"]] if record["winner_id"] is not None else None,
            regulation_result=record["result_type"], has_super_over=bool(record["has_super_over"]),
            method=record["method"], margin_runs=record["margin_runs"], margin_wickets=record["margin_wickets"],
            toss_winner=names.get(record["toss_winner_id"]), toss_decision=record["toss_decision"],
            regulation_innings=result[False], super_over_innings=result[True])
