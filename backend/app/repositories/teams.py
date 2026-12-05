"""Factual franchise records and regulation scoring, with all outcome rates withheld."""
from sqlalchemy import select, func, bindparam, case, or_, and_, union_all, literal, cast, String

from .catalog import matches, teams, CatalogRepository, match_predicates
from .analytics import d, AnalyticsRepository
from .players import pagination
from ..queries import MatchScope
from ..errors import APIError
from ..schemas import TeamRef, TeamMetrics, TeamRow, TeamProfile, Page, Sample
from ..services.metrics import count, ratio
from ..services.policy import withheld, EXPLORER_DEFINITION_VERSION


def explorer_version(metric):
    return type(metric).model_validate(metric.model_dump() | {"definition_version": EXPLORER_DEFINITION_VERSION})


def metric_page(rows, query, identifier):
    available = [row for row in rows if getattr(row.metrics, query.sort).status == "available"]
    missing = [row for row in rows if getattr(row.metrics, query.sort).status != "available"]
    available.sort(key=identifier)
    available.sort(key=lambda row: getattr(row.metrics, query.sort).value, reverse=query.order == "desc")
    missing.sort(key=identifier)
    ordered = available + missing
    start = (query.page-1)*query.page_size
    return Page(items=ordered[start:start+query.page_size], pagination=pagination(query, len(ordered)))


def validate_fixtures(session, selected, params):
    """Fail on contradictory match state or missing required regulation facts."""
    m = selected.c
    invalid = or_(~m.result_type.in_(["win", "tie", "no_result"]),
        ~m.is_tie.in_([0, 1]), ~m.is_no_result.in_([0, 1]), ~m.has_super_over.in_([0, 1]),
        m.is_tie != case((m.result_type == "tie", 1), else_=0),
        m.is_no_result != case((m.result_type == "no_result", 1), else_=0),
        m.team1_id == m.team2_id,
        and_(m.result_type == "win", m.winner_id.is_(None)),
        and_(m.result_type == "no_result", m.winner_id.is_not(None)),
        and_(m.winner_id.is_not(None), ~or_(m.winner_id == m.team1_id, m.winner_id == m.team2_id)))
    if session.select(select(m.match_id).where(invalid).limit(1), params):
        raise APIError(503, "DATA_INCONSISTENT", "Recorded match outcomes are inconsistent.")
    recorded = select(d.c.match_id).select_from(d.join(selected, d.c.match_id == m.match_id)).where(
        d.c.is_super_over == 0).distinct().cte("recorded_regulation_matches")
    if session.select(select(m.match_id).select_from(selected.outerjoin(recorded, m.match_id == recorded.c.match_id))
                      .where(m.result_type != "no_result", recorded.c.match_id.is_(None)).limit(1), params):
        raise APIError(503, "DATA_INCONSISTENT", "A completed match has no recorded regulation deliveries.")
    invalid_delivery = select(d.c.match_id).select_from(d.join(selected, d.c.match_id == m.match_id)).where(or_(
        ~d.c.is_super_over.in_([0, 1]), d.c.batting_team_id == d.c.bowling_team_id,
        ~or_(d.c.batting_team_id == m.team1_id, d.c.batting_team_id == m.team2_id),
        ~or_(d.c.bowling_team_id == m.team1_id, d.c.bowling_team_id == m.team2_id))).limit(1)
    if session.select(invalid_delivery, params):
        raise APIError(503, "DATA_INCONSISTENT", "A delivery's team or innings relationship is inconsistent.")


def team_metrics(record, scoring, *, season=False):
    n = int(record.get("matches", 0))
    values = {key: explorer_version(count("team."+key, int(record.get(key, 0)), n))
        for key in ("matches", "wins", "losses", "ties", "no_results", "unresolved_ties", "decided_matches")}
    if values["wins"].value + values["losses"].value + values["no_results"].value + values["unresolved_ties"].value != n:
        raise APIError(503, "DATA_INCONSISTENT", "The final-outcome counts do not reconcile.")
    runs, balls = int(scoring.get("runs", 0)), int(scoring.get("balls", 0))
    return TeamMetrics(**values,
        win_pct=withheld("team.season_win_pct" if season else "team.win_pct", Sample(unit="matches", count=n, minimum=10),
                         reason_code="M02_OUTCOME_RATES_NOT_RELEASED"),
        win_pct_excl_ties=withheld("team.win_pct_excl_ties", Sample(unit="matches", count=n, minimum=10),
                                  reason_code="M01_REMAINS_UNRESOLVED"),
        regulation_runs=explorer_version(count("team.regulation_runs", runs, n, unit="runs")),
        legal_balls=explorer_version(count("team.legal_balls", balls, n, unit="balls")),
        pooled_run_rate=explorer_version(ratio("team.pooled_run_rate", runs, balls, scale=6, unit="runs_per_over")))


class TeamRepository:
    def __init__(self, session):
        self.session = session

    def identity(self, team_id):
        rows = self.session.select(select(teams).where(teams.c.team_id == bindparam("focal_team")), {"focal_team": team_id})
        if not rows:
            raise APIError(404, "NOT_FOUND", "The requested franchise does not exist.")
        return TeamRef(team_id=rows[0]["team_id"], name=rows[0]["team_name"])

    def population(self, query, focal=None):
        catalog = CatalogRepository(self.session)
        catalog.validate_ids(query)
        conditions, params = match_predicates(query)
        if focal is not None:
            params["focal_team"] = focal
            conditions.append(or_(matches.c.team1_id == bindparam("focal_team"), matches.c.team2_id == bindparam("focal_team")))
        opponent = getattr(query, "opponent_id", None)
        if opponent is not None:
            catalog.validate_ids(MatchScope(team_id=[opponent]))
            params["opponent"] = opponent
            conditions.append(or_(
                and_(matches.c.team1_id == bindparam("focal_team"), matches.c.team2_id == bindparam("opponent")),
                and_(matches.c.team2_id == bindparam("focal_team"), matches.c.team1_id == bindparam("opponent"))))
        selected = select(matches).where(*conditions).cte("team_matches")
        validate_fixtures(self.session, selected, params)
        reg = select(d, selected.c.season).select_from(d.join(selected, d.c.match_id == selected.c.match_id))
        return selected, reg.where(d.c.is_super_over == 0).cte("team_regulation"), params

    def rollups(self, selected, reg, params):
        m = selected.c
        records = union_all(*[select(m.match_id, m.season, m[key].label("team_id"), m.winner_id, m.result_type)
                              for key in ("team1_id", "team2_id")]).cte("team_records")
        r = records.c
        aggregates = [func.count().label("matches")]
        for name, condition in (
            ("wins", r.winner_id == r.team_id),
            ("losses", and_(r.winner_id.is_not(None), r.winner_id != r.team_id)),
            ("ties", r.result_type == "tie"), ("no_results", r.result_type == "no_result"),
            ("unresolved_ties", and_(r.result_type == "tie", r.winner_id.is_(None))),
            ("decided_matches", r.winner_id.is_not(None))):
            aggregates.append(func.sum(case((condition, 1), else_=0)).label(name))
        statement = select(r.season, r.team_id, *aggregates).group_by(r.team_id, r.season)
        season_counts = [dict(row) for row in self.session.select(statement, params)]
        counts, totals = [], {}
        for row in season_counts:
            counts.append(row | {"bucket": "season", "key": str(row["season"])})
            total = totals.setdefault(row["team_id"], {"team_id": row["team_id"], "bucket": "total", "key": ""})
            for name in ("matches", "wins", "losses", "ties", "no_results", "unresolved_ties", "decided_matches"):
                total[name] = total.get(name, 0) + int(row[name])
        counts.extend(totals.values())
        scoring = [func.sum(reg.c.runs_total).label("runs"), func.sum(reg.c.is_legal_delivery).label("balls")]
        statement = select(reg.c.season, reg.c.batting_team_id.label("team_id"), *scoring).group_by(reg.c.batting_team_id, reg.c.season)
        scores = {}
        for row in self.session.select(statement, params):
            scores[("season", str(row["season"]), row["team_id"])] = dict(row)
            total = scores.setdefault(("total", "", row["team_id"]), {"runs": 0, "balls": 0})
            total["runs"] += int(row["runs"])
            total["balls"] += int(row["balls"])
        return counts, scores

    def collection(self, query):
        selected, reg, params = self.population(query)
        counts, scores = self.rollups(selected, reg, params)
        names = {r["team_id"]: r["team_name"] for r in self.session.select(select(teams))}
        rows = []
        for record in counts:
            if record["bucket"] != "total":
                continue
            team_id = record["team_id"]
            if team_id not in names:
                raise APIError(503, "DATA_INCONSISTENT", "A fixture franchise has no identity.")
            rows.append(TeamRow(team=TeamRef(team_id=team_id, name=names[team_id]),
                metrics=team_metrics(record, scores.get(("total", "", team_id), {}))))
        return metric_page(rows, query, lambda row: row.team.team_id)

    def profile(self, team_id, query):
        team = self.identity(team_id)
        selected, reg, params = self.population(query, team_id)
        counts, scores = self.rollups(selected, reg, params)
        counts = [record for record in counts if record["team_id"] == team_id]
        total = next((record for record in counts if record["bucket"] == "total"), {})
        innings = select(reg.c.match_id, reg.c.innings_no, reg.c.batting_team_id).where(
            reg.c.innings_no.in_([1, 2])).distinct().cte("team_roles")
        # A regulation innings cannot have two recorded batting sides.
        if self.session.select(select(innings.c.match_id).group_by(innings.c.match_id, innings.c.innings_no)
                               .having(func.count() != 1).limit(1), params):
            raise APIError(503, "DATA_INCONSISTENT", "A regulation innings has ambiguous team roles.")
        role_counts = {int(row["innings_no"]): int(row["n"]) for row in self.session.select(
            select(innings.c.innings_no, func.count().label("n")).where(innings.c.batting_team_id == bindparam("focal_team"))
            .group_by(innings.c.innings_no), params)}
        return TeamProfile(team=team, metrics=team_metrics(total, scores.get(("total", "", team_id), {})),
            seasons=[{"season": int(record["key"]), "metrics": team_metrics(record,
                scores.get(("season", record["key"], team_id), {}), season=True)}
                for record in sorted((r for r in counts if r["bucket"] == "season"), key=lambda r: int(r["key"]))],
            roles=[{"role": role, "matches": explorer_version(count("team.matches", role_counts.get(innings_no, 0), role_counts.get(innings_no, 0))),
                "win_pct": withheld("team.role_win_pct", Sample(unit="matches", count=role_counts.get(innings_no, 0), minimum=10),
                                    reason_code="M02_REMAINS_UNRESOLVED")}
                for innings_no, role in ((1, "batting_first"), (2, "chasing"))],
            phases={side: AnalyticsRepository(self.session).phases_for_population(
                select(reg).where(reg.c[field] == bindparam("focal_team")).cte("focal_"+side), params)
                for side, field in (("batting", "batting_team_id"), ("bowling", "bowling_team_id"))})
