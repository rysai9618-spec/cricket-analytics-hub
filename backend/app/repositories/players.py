"""Player identity/search and scoped SQL rollups; never imports the batch pipeline."""
from sqlalchemy import (table, column, select, func, bindparam, or_, and_, case,
                        literal, union_all, cast, String)

from .catalog import matches, CatalogRepository, match_predicates
from .analytics import d, squads
from ..errors import APIError
from ..queries import MatchScope
from ..schemas import (PlayerRef, PlayerProfile, Page, Pagination, BattingMetrics,
                       BowlingMetrics, Sample, AdvancedMetrics)
from ..services.metrics import count, ratio
from ..services.policy import withheld

people = table("dim_players", column("player_id"), column("person_id"),
               column("player_name"), column("name_variants"))


def pagination(query, total):
    pages = (total + query.page_size - 1) // query.page_size
    return Pagination(page=query.page, page_size=query.page_size, total_items=total,
        total_pages=pages, has_next=query.page < pages,
        has_previous=bool(total and query.page > 1))


def batting_metrics(n, *, phase=False):
    minimum = 300 if phase else 500
    return BattingMetrics(
        **{key: count("batting." + key, n.get(key, 0), n.get("innings", 0), "innings")
           for key in ("innings", "runs", "balls_faced", "dismissals", "fours", "sixes")},
        matches_played=count("batting.matches_played", n["matches_played"], n["matches_played"]),
        average=ratio("batting.average", n.get("runs", 0), n.get("dismissals", 0),
            unit="runs_per_dismissal", minimum=30, sample_unit="dismissals"),
        strike_rate=ratio("batting.strike_rate", n.get("runs", 0), n.get("balls_faced", 0),
            scale=100, unit="runs_per_100_balls_faced", minimum=minimum,
            sample_unit="balls_faced", blocked=phase),
        boundary_run_pct=ratio("batting.boundary_run_pct", 4*n.get("fours", 0)+6*n.get("sixes", 0),
            n.get("runs", 0), scale=100, unit="percent", minimum=minimum,
            sample_unit="balls_faced", sample_count=n.get("balls_faced", 0)),
        batter_dot_pct=ratio("batting.batter_dot_pct", n.get("dots", 0), n.get("balls_faced", 0),
            scale=100, unit="percent", minimum=minimum, sample_unit="balls_faced"))


def bowling_metrics(n):
    return BowlingMetrics(
        **{key: count("bowling." + key, n.get(key, 0), n.get("innings", 0), "innings")
           for key in ("innings", "legal_balls", "runs_conceded", "wickets")},
        matches_played=count("bowling.matches_played", n["matches_played"], n["matches_played"]),
        economy=ratio("bowling.economy", n.get("runs_conceded", 0), n.get("legal_balls", 0),
            scale=6, unit="runs_per_over", minimum=500),
        average=ratio("bowling.average", n.get("runs_conceded", 0), n.get("wickets", 0),
            unit="runs_per_wicket", minimum=30, sample_unit="wickets"),
        strike_rate=ratio("bowling.strike_rate", n.get("legal_balls", 0), n.get("wickets", 0),
            unit="balls_per_wicket", minimum=30, sample_unit="wickets"),
        team_scoreless_dot_pct=ratio("bowling.team_scoreless_dot_pct", n.get("dots", 0), n.get("legal_balls", 0),
            scale=100, unit="percent", minimum=500))


class PlayerRepository:
    def __init__(self, session):
        self.session = session

    def identity(self, person_id):
        rows = self.session.select(select(people).where(people.c.person_id == bindparam("person")),
                                   {"person": person_id})
        if not rows:
            raise APIError(404, "NOT_FOUND", "The requested player does not exist.")
        return rows[0]

    def directory_statement(self, query):
        CatalogRepository(self.session).validate_ids(query)
        conditions, params = match_predicates(query)
        selected = select(matches).where(*conditions).cte("directory_matches")
        selected_people = select(squads.c.player_id).select_from(squads.join(
            selected, squads.c.match_id == selected.c.match_id)).distinct().cte("directory_people")
        statement = select(people.c.person_id, people.c.player_name).select_from(
            people.join(selected_people, people.c.player_id == selected_people.c.player_id))
        if query.q is not None:
            escaped = query.q.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
            params["search"] = "%" + escaped + "%"
            statement = statement.where(or_(
                func.lower(people.c.player_name).like(bindparam("search"), escape="!"),
                func.lower(people.c.name_variants).like(bindparam("search"), escape="!")))
        return statement, params, selected_people

    def directory(self, query):
        statement, params, participants = self.directory_statement(query)
        # A missing player join must not silently remove a selected participant.
        missing = select(participants.c.player_id).select_from(participants.outerjoin(
            people, people.c.player_id == participants.c.player_id)).where(people.c.player_id.is_(None)).limit(1)
        if self.session.select(missing, params):
            raise APIError(503, "DATA_INCONSISTENT", "A squad participant has no player identity.")
        total = int(self.session.select(select(func.count().label("n")).select_from(statement.subquery()), params)[0]["n"])
        page = pagination(query, total)
        name = func.lower(people.c.player_name)
        statement = statement.order_by(name.asc() if query.order == "asc" else name.desc(), people.c.person_id.asc())
        params.update(limit=query.page_size, offset=(query.page-1)*query.page_size)
        rows = self.session.select(statement.limit(bindparam("limit")).offset(bindparam("offset")), params)
        return Page[PlayerRef](items=[PlayerRef(person_id=r["person_id"], name=r["player_name"]) for r in rows], pagination=page)

    def population(self, identity, query, kind):
        catalog = CatalogRepository(self.session)
        catalog.validate_ids(query)
        extras = query.represented_team_id + ([query.opponent_id] if query.opponent_id else [])
        if extras:
            catalog.validate_ids(MatchScope(team_id=sorted(set(extras))))
        conditions, params = match_predicates(query)
        params["internal_player"] = identity["player_id"]
        selected = select(matches).where(*conditions).cte("player_matches")
        relation = squads.join(selected, squads.c.match_id == selected.c.match_id)
        player_squads = select(squads.c.match_id, squads.c.team_id, selected.c.season).select_from(relation)
        player_squads = player_squads.where(squads.c.player_id == bindparam("internal_player"))
        invalid = player_squads.where(~or_(squads.c.team_id == selected.c.team1_id,
                                         squads.c.team_id == selected.c.team2_id)).limit(1)
        ambiguous = select(squads.c.match_id).select_from(relation).where(
            squads.c.player_id == bindparam("internal_player")).group_by(squads.c.match_id).having(func.count() != 1).limit(1)
        if self.session.select(invalid, params) or self.session.select(ambiguous, params):
            raise APIError(503, "DATA_INCONSISTENT", "The selected player's squad relationship is inconsistent.")
        if query.represented_team_id:
            player_squads = player_squads.where(squads.c.team_id.in_(bindparam("represented", expanding=True)))
            params["represented"] = query.represented_team_id
        if query.opponent_id is not None:
            params["opponent"] = query.opponent_id
            player_squads = player_squads.where(or_(
                and_(squads.c.team_id == selected.c.team1_id, selected.c.team2_id == bindparam("opponent")),
                and_(squads.c.team_id == selected.c.team2_id, selected.c.team1_id == bindparam("opponent"))))
        player_squads = player_squads.cte("player_squads")
        team = d.c.batting_team_id if kind == "batting" else d.c.bowling_team_id
        other = d.c.bowling_team_id if kind == "batting" else d.c.batting_team_id
        participant = (or_(*[d.c[key] == bindparam("internal_player") for key in
                       ("batter_id", "non_striker_id", "player_out_id")]) if kind == "batting"
                       else d.c.bowler_id == bindparam("internal_player"))
        filters = [d.c.is_super_over == 0, participant]
        if query.phase:
            filters.append(d.c.phase.in_(bindparam("phases", expanding=True)))
            params["phases"] = [p.title() for p in query.phase]
        if query.innings_no:
            filters.append(d.c.innings_no.in_(bindparam("innings", expanding=True)))
            params["innings"] = query.innings_no
        required = select(d.c.match_id).select_from(d.join(selected, d.c.match_id == selected.c.match_id)).where(*filters)
        if query.represented_team_id:
            required = required.where(team.in_(bindparam("represented", expanding=True)))
        if query.opponent_id is not None:
            required = required.where(other == bindparam("opponent"))
        matching_squad = select(literal(1)).select_from(player_squads).where(
            player_squads.c.match_id == d.c.match_id, player_squads.c.team_id == team).correlate(d).exists()
        if self.session.select(required.where(~matching_squad).limit(1), params):
            raise APIError(503, "DATA_INCONSISTENT", "A performance has no corresponding selected squad relationship.")
        reg = select(d, player_squads.c.season).select_from(d.join(player_squads,
            and_(d.c.match_id == player_squads.c.match_id, team == player_squads.c.team_id))).where(*filters).cte("player_regulation")
        return reg, player_squads, params

    def rollups(self, identity, query, kind):
        reg, selected_squads, params = self.population(identity, query, kind)
        def total(expression):
            return func.coalesce(func.sum(expression), 0)
        innings = func.count(func.distinct(func.concat(reg.c.match_id, ":", reg.c.innings_no))).label("innings")
        if kind == "batting":
            striker = reg.c.batter_id == bindparam("internal_player")
            aggregates = [innings] + [total(case((striker, reg.c[key]), else_=0)).label(label)
                for label, key in (("runs", "runs_off_bat"), ("balls_faced", "is_ball_faced"),
                                   ("fours", "is_boundary_4"), ("sixes", "is_boundary_6"))]
            aggregates += [total(case((and_(striker, reg.c.is_ball_faced == 1, reg.c.runs_off_bat == 0), 1), else_=0)).label("dots"),
                total(case((reg.c.player_out_id == bindparam("internal_player"), reg.c.is_batter_dismissal), else_=0)).label("dismissals")]
        else:
            aggregates = [innings] + [total(reg.c[key]).label(label) for label, key in (
                ("legal_balls", "is_legal_delivery"), ("runs_conceded", "bowler_runs"),
                ("wickets", "is_bowler_wicket"), ("dots", "is_dot_ball"))]
        statements = (
            select(literal("total").label("bucket"), literal("").label("key"), *aggregates).select_from(reg),
            select(literal("season").label("bucket"), cast(reg.c.season, String).label("key"), *aggregates).group_by(reg.c.season),
            select(literal("phase").label("bucket"), reg.c.phase.label("key"), *aggregates).group_by(reg.c.phase))
        # Separate bounded rollups avoid mixing stored phase collation with
        # connection-collation literals in a MySQL UNION; no schema changes.
        rows = [dict(row) for statement in statements for row in self.session.select(statement, params)]
        squad_rows = self.session.select(select(selected_squads.c.season, func.count().label("n"))
                                        .group_by(selected_squads.c.season), params)
        by_season = {int(r["season"]): int(r["n"]) for r in squad_rows}
        for row in rows:
            row["matches_played"] = by_season.get(int(row["key"]), 0) if row["bucket"] == "season" else sum(by_season.values())
            for key in row.keys() - {"bucket", "key"}:
                row[key] = int(row[key])
        return rows

    def profile(self, person_id, query):
        identity = self.identity(person_id)
        batting = self.rollups(identity, query, "batting")
        bowling = self.rollups(identity, query, "bowling")
        totals = {"batting": next(r for r in batting if r["bucket"] == "total"),
                  "bowling": next(r for r in bowling if r["bucket"] == "total")}
        def seasons(rows, build):
            return [{"season": int(row["key"]), "metrics": build(row)} for row in
                    sorted((r for r in rows if r["bucket"] == "season"), key=lambda r: int(r["key"]))]
        def phases(rows, build):
            result = []
            for name in ("Powerplay", "Middle", "Death"):
                for row in rows:
                    if row["bucket"] == "phase" and row["key"] == name:
                        result.append({"phase": name.lower(), "metrics": build(row)})
            if any(r["bucket"] == "phase" and r["key"] not in {"Powerplay", "Middle", "Death"} for r in rows):
                raise APIError(503, "DATA_INCONSISTENT", "An observed regulation phase is unsupported.")
            return result
        return PlayerProfile(player=PlayerRef(person_id=identity["person_id"], name=identity["player_name"]),
            batting=batting_metrics(totals["batting"], phase=bool(query.phase)), bowling=bowling_metrics(totals["bowling"]),
            batting_by_season=seasons(batting, lambda row: batting_metrics(row, phase=bool(query.phase))),
            bowling_by_season=seasons(bowling, bowling_metrics),
            batting_by_phase=phases(batting, lambda row: batting_metrics(row, phase=True)),
            bowling_by_phase=phases(bowling, bowling_metrics),
            advanced=AdvancedMetrics(
                consistency_score=withheld("batting.consistency_score", Sample(unit="innings", count=totals["batting"]["innings"], minimum=10),
                    "relative_index", reason_code="ADVANCED_NOT_RELEASED"),
                run_contribution_pct=withheld("batting.run_contribution_pct", Sample(unit="matches", count=totals["batting"]["matches_played"]),
                    reason_code="ADVANCED_NOT_RELEASED")))
