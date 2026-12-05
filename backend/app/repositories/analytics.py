"""Bound, read-only aggregation of existing facts for the three approved routes."""
from sqlalchemy import table, column, select, func, union, bindparam, case, and_
from .catalog import matches, teams, CatalogRepository, match_predicates
from ..queries import MatchScope
from ..schemas import (Overview, OverviewTotals, SeasonRow, PhaseRow, BattingRow,
                       BowlingRow, BattingMetrics, BowlingMetrics, PlayerRef)
from ..services.metrics import count, ratio, paginate
from ..errors import APIError

d = table("fact_deliveries", *map(column, ("match_id", "innings_no", "batter_id", "non_striker_id", "bowler_id",
    "player_out_id", "batting_team_id", "bowling_team_id", "runs_off_bat", "runs_total", "bowler_runs",
    "is_legal_delivery", "is_ball_faced", "is_boundary_4", "is_boundary_6", "is_bowler_wicket",
    "is_batter_dismissal", "is_dot_ball", "is_super_over", "phase", "phase_order")))
squads = table("fact_squads", column("match_id"), column("team_id"), column("player_id"))
players = table("dim_players", column("player_id"), column("person_id"), column("player_name"))


class AnalyticsRepository:
    def __init__(self, session):
        self.session = session

    def populations(self, query, kind=None):
        catalog = CatalogRepository(self.session)
        catalog.validate_ids(query)
        conditions, params = match_predicates(query)
        selected = select(matches).where(*conditions).cte("scope_matches")
        statement = select(d, selected.c.season).select_from(d.join(selected, d.c.match_id == selected.c.match_id)).where(d.c.is_super_over == 0)
        if kind:
            if query.represented_team_id:
                catalog.validate_ids(MatchScope(team_id=query.represented_team_id))
                field = d.c.batting_team_id if kind == "batting" else d.c.bowling_team_id
                statement = statement.where(field.in_(bindparam("represented", expanding=True)))
                params["represented"] = query.represented_team_id
            if query.phase:
                statement = statement.where(d.c.phase.in_(bindparam("phase", expanding=True)))
                params["phase"] = [p.title() for p in query.phase]
            if query.innings_no:
                statement = statement.where(d.c.innings_no.in_(bindparam("innings", expanding=True)))
                params["innings"] = query.innings_no
        return selected, statement.cte("regulation"), params

    def overview(self, query):
        selected, reg, params = self.populations(query)
        summary = self.session.select(select(func.count().label("matches"),
            func.count(func.distinct(selected.c.venue_id)).label("venues")).select_from(selected), params)[0]
        n = int(summary["matches"])
        participants = self.session.select(select(func.count(func.distinct(squads.c.player_id)).label("players"))
            .select_from(squads.join(selected, squads.c.match_id == selected.c.match_id)), params)[0]["players"]
        # Broad phase aggregation can exceed the socket read deadline under
        # competing reads. Bound each scan to an observed fixture season, in
        # this same snapshot. Merge raw counts, never rounded seasonal rates.
        season_counts = self.session.select(select(selected.c.season, func.count().label("matches"))
            .group_by(selected.c.season).order_by(selected.c.season), params)
        seasons, phase_totals = [], {}
        runs = 0
        for season in season_counts:
            phases = self.session.select(select(reg.c.phase, reg.c.phase_order,
                func.sum(reg.c.runs_total).label("runs"), func.sum(reg.c.is_legal_delivery).label("balls"),
                func.sum(reg.c.is_bowler_wicket).label("wickets"), func.sum(reg.c.is_batter_dismissal).label("dismissals"))
                .where(reg.c.season == bindparam("internal_overview_season"))
                .group_by(reg.c.phase, reg.c.phase_order).order_by(reg.c.phase_order),
                params | {"internal_overview_season": season["season"]})
            season_runs = sum(int(row["runs"]) for row in phases)
            season_balls = sum(int(row["balls"]) for row in phases)
            runs += season_runs
            season_matches = int(season["matches"])
            seasons.append(SeasonRow(season=season["season"],
                matches=count("overview.matches", season_matches, season_matches),
                regulation_runs=count("overview.regulation_runs", season_runs, season_matches, unit="runs"),
                pooled_run_rate=ratio("overview.pooled_run_rate", season_runs, season_balls, scale=6, unit="runs_per_over")))
            for row in phases:
                key = (row["phase"], row["phase_order"])
                total = phase_totals.setdefault(key, {"phase": row["phase"], "phase_order": row["phase_order"],
                    **{field: 0 for field in ("runs", "balls", "wickets", "dismissals")}})
                for field in ("runs", "balls", "wickets", "dismissals"):
                    total[field] += int(row[field])
        total = OverviewTotals(matches=count("overview.matches", n, n),
            players_in_squads=count("overview.players_in_squads", int(participants), n),
            venues=count("overview.venues", int(summary["venues"]), n),
            regulation_runs=count("overview.regulation_runs", int(runs), n, unit="runs"))
        phase_rows = []
        for r in sorted(phase_totals.values(), key=lambda row: row["phase_order"]):
            phase_rows.append(PhaseRow(phase=r["phase"].lower(),
                **{name: count("phase."+name, int(r[key]), int(r["balls"]), "legal_balls", unit)
                   for name,key,unit in (("runs","runs","runs"),("legal_balls","balls","balls"),
                       ("bowler_wickets","wickets","wickets"),("batter_dismissals","dismissals","dismissals"))},
                run_rate=ratio("phase.run_rate", int(r["runs"]), int(r["balls"]), scale=6, unit="runs_per_over")))
        return Overview(totals=total, seasons=seasons, phases=phase_rows)

    def match_counts(self, selected, query, params):
        statement = select(squads.c.player_id, func.count(func.distinct(squads.c.match_id)).label("matches"))
        statement = statement.select_from(squads.join(selected, squads.c.match_id == selected.c.match_id))
        if query.represented_team_id:
            statement = statement.where(squads.c.team_id.in_(bindparam("represented", expanding=True)))
        return {r["player_id"]: int(r["matches"]) for r in self.session.select(statement.group_by(squads.c.player_id), params)}

    def batting(self, query):
        if query.phase and query.sort == "strike_rate":
            raise APIError(422, "METRIC_UNAVAILABLE", "Phase batting strike rates remain withheld under M03.")
        selected, reg, params = self.populations(query, "batting")
        return self.batting_from_population(selected, reg, params, query, partition_seasons=True)

    def _batting_totals(self, reg, params):
        """Existing appearance/dismissal rules, returning only raw counts."""
        appearances = union(*[
            select(reg.c.match_id, reg.c.innings_no, reg.c[key].label("player_id")).where(reg.c[key].is_not(None))
            for key in ("batter_id", "non_striker_id", "player_out_id")]).cte("appearances")
        innings = select(appearances.c.player_id, func.count().label("innings")).group_by(appearances.c.player_id).cte("innings")
        stats = select(reg.c.batter_id.label("player_id"), func.sum(reg.c.runs_off_bat).label("runs"),
            func.sum(reg.c.is_ball_faced).label("balls_faced"), func.sum(reg.c.is_boundary_4).label("fours"),
            func.sum(reg.c.is_boundary_6).label("sixes"),
            func.sum(case((and_(reg.c.is_ball_faced == 1, reg.c.runs_off_bat == 0), 1), else_=0)).label("dots"))
        stats = stats.group_by(reg.c.batter_id).cte("batting_stats")
        outs = select(reg.c.player_out_id.label("player_id"), func.sum(reg.c.is_batter_dismissal).label("dismissals"))
        outs = outs.where(reg.c.player_out_id.is_not(None)).group_by(reg.c.player_out_id).cte("dismissals")
        # Separate bounded player-level aggregates avoid MySQL repeatedly
        # evaluating the appearance union inside one large outer-join plan.
        appearance_rows = self.session.select(select(innings),params)
        stat_rows = {r["player_id"]:r for r in self.session.select(select(stats),params)}
        out_rows = {r["player_id"]:r for r in self.session.select(select(outs),params)}
        values=[]
        for appearance in appearance_rows:
            person=appearance["player_id"]
            values.append({**dict(appearance),
                **{key:stat_rows.get(person,{}).get(key,0) for key in ("runs","balls_faced","fours","sixes","dots")},
                "dismissals":out_rows.get(person,{}).get("dismissals",0)})
        return values

    def batting_from_population(self, selected, reg, params, query, *, partition_seasons=False):
        """Career scans are season-bounded; narrow scorecards retain their path.

        Innings counts are additive across seasons because a fixture belongs to
        one season. Qualify, round, sort and paginate only after all parts pass.
        Failures propagate; this method neither retries nor publishes a part.
        """
        populations = [(reg, params)]
        if partition_seasons:
            seasons = self.session.select(select(selected.c.season).distinct().order_by(selected.c.season), params)
            populations = [(select(reg).where(reg.c.season == bindparam("internal_batting_season"))
                .cte("batting_season"), params | {"internal_batting_season": row["season"]}) for row in seasons]
        fields = ("innings", "runs", "balls_faced", "fours", "sixes", "dots", "dismissals")
        values = {}
        for population, parameters in populations:
            for row in self._batting_totals(population, parameters):
                total = values.setdefault(row["player_id"], {"player_id": row["player_id"],
                    **{field: 0 for field in fields}})
                for field in fields:
                    total[field] += int(row[field])
        identities = {r["player_id"]:r for r in self.session.select(select(players))}
        played = self.match_counts(selected, query, params)
        minimum_balls = query.min_balls_faced or (300 if query.phase else 500)
        minimum_outs = query.min_dismissals or 30
        output = []
        for r in values.values():
            if r["player_id"] not in identities:
                raise APIError(503,"DATA_INCONSISTENT","A performance participant has no player identity.")
            r = r | dict(identities[r["player_id"]])
            numbers = {key:int(r[key]) for key in ("innings","runs","balls_faced","fours","sixes","dismissals","dots")}
            numbers["matches_played"] = played.get(r["player_id"],0)
            counts = {key:count("batting."+key,numbers[key],numbers["innings"],"innings")
                for key in ("matches_played","innings","runs","balls_faced","dismissals","fours","sixes")}
            metrics = BattingMetrics(**counts,
                average=ratio("batting.average",numbers["runs"],numbers["dismissals"],unit="runs_per_dismissal",minimum=minimum_outs,sample_unit="dismissals"),
                strike_rate=ratio("batting.strike_rate",numbers["runs"],numbers["balls_faced"],scale=100,unit="runs_per_100_balls_faced",minimum=minimum_balls,sample_unit="balls_faced",blocked=bool(query.phase)),
                boundary_run_pct=ratio("batting.boundary_run_pct",4*numbers["fours"]+6*numbers["sixes"],numbers["runs"],scale=100,unit="percent",minimum=minimum_balls,sample_unit="balls_faced",sample_count=numbers["balls_faced"]),
                batter_dot_pct=ratio("batting.batter_dot_pct",numbers["dots"],numbers["balls_faced"],scale=100,unit="percent",minimum=minimum_balls,sample_unit="balls_faced"))
            output.append(BattingRow(player=PlayerRef(person_id=r["person_id"],name=r["player_name"]),metrics=metrics))
        return paginate(output, query)

    def bowling(self, query):
        selected, reg, params = self.populations(query, "bowling")
        return self.bowling_from_population(selected, reg, params, query, partition_seasons=True)

    def _bowling_totals(self, reg, params):
        """Raw additive totals; never qualify, round, sort or paginate a part."""
        innings = select(reg.c.bowler_id.label("player_id"), reg.c.match_id, reg.c.innings_no,
            func.sum(reg.c.is_legal_delivery).label("legal_balls"), func.sum(reg.c.bowler_runs).label("runs_conceded"),
            func.sum(reg.c.is_bowler_wicket).label("wickets"), func.sum(reg.c.is_dot_ball).label("dots"))
        innings = innings.group_by(reg.c.bowler_id,reg.c.match_id,reg.c.innings_no).cte("bowling_innings")
        statement = select(innings.c.player_id, players.c.person_id, players.c.player_name, func.count().label("innings"),
            *[func.sum(innings.c[key]).label(key) for key in ("legal_balls","runs_conceded","wickets","dots")])
        statement = statement.select_from(innings.join(players,innings.c.player_id == players.c.player_id))
        return self.session.select(statement.group_by(innings.c.player_id, players.c.person_id, players.c.player_name),params)

    def bowling_from_population(self, selected, reg, params, query, *, partition_seasons=False):
        """Internal reuse; public career reads split by observed fixture season.

        The all-time MySQL plan crosses the five-second socket read limit under
        mixed load. Disjoint season predicates keep each aggregate small while
        retaining all filters and the caller's one consistent read-only snapshot.
        Match scorecards already select one innings and keep their existing path.
        No failed part is retried and no partial result leaves this method.
        """
        populations = [(reg, params)]
        if partition_seasons:
            seasons = self.session.select(select(selected.c.season).distinct().order_by(selected.c.season), params)
            populations = [(select(reg).where(reg.c.season == bindparam("internal_bowling_season"))
                .cte("bowling_season"), params | {"internal_bowling_season": row["season"]}) for row in seasons]
        values = {}
        fields = ("innings", "legal_balls", "runs_conceded", "wickets", "dots")
        for population, parameters in populations:
            for row in self._bowling_totals(population, parameters):
                total = values.setdefault(row["player_id"], {
                    **{key: row[key] for key in ("player_id", "person_id", "player_name")},
                    **{key: 0 for key in fields}})
                for key in fields:
                    total[key] += int(row[key])
        played = self.match_counts(selected,query,params)
        min_balls, min_wickets = query.min_legal_balls or 500, query.min_wickets or 30
        output=[]
        for r in values.values():
            n={key:int(r[key]) for key in ("innings","legal_balls","runs_conceded","wickets","dots")}
            n["matches_played"] = played.get(r["player_id"],0)
            metrics = BowlingMetrics(**{key:count("bowling."+key,n[key],n["innings"],"innings")
                for key in ("matches_played","innings","legal_balls","runs_conceded","wickets")},
                economy=ratio("bowling.economy",n["runs_conceded"],n["legal_balls"],scale=6,unit="runs_per_over",minimum=min_balls),
                average=ratio("bowling.average",n["runs_conceded"],n["wickets"],unit="runs_per_wicket",minimum=min_wickets,sample_unit="wickets"),
                strike_rate=ratio("bowling.strike_rate",n["legal_balls"],n["wickets"],unit="balls_per_wicket",minimum=min_wickets,sample_unit="wickets"),
                team_scoreless_dot_pct=ratio("bowling.team_scoreless_dot_pct",n["dots"],n["legal_balls"],scale=100,unit="percent",minimum=min_balls))
            output.append(BowlingRow(player=PlayerRef(person_id=r["person_id"],name=r["player_name"]),metrics=metrics))
        return paginate(output,query)

    def phases_for_population(self, reg, params):
        rows = self.session.select(select(reg.c.phase, reg.c.phase_order,
            func.sum(reg.c.runs_total).label("runs"),
            func.sum(reg.c.is_legal_delivery).label("balls"),
            func.sum(reg.c.is_bowler_wicket).label("wickets"),
            func.sum(reg.c.is_batter_dismissal).label("dismissals"))
            .group_by(reg.c.phase, reg.c.phase_order).order_by(reg.c.phase_order), params)
        result = []
        for row in rows:
            if row["phase"] not in {"Powerplay", "Middle", "Death"}:
                raise APIError(503, "DATA_INCONSISTENT", "An observed regulation phase is unsupported.")
            result.append(PhaseRow(phase=row["phase"].lower(),
                **{key: count("phase."+key, int(row[source]), int(row["balls"]), "legal_balls", unit)
                   for key, source, unit in (("runs", "runs", "runs"), ("legal_balls", "balls", "balls"),
                    ("bowler_wickets", "wickets", "wickets"), ("batter_dismissals", "dismissals", "dismissals"))},
                run_rate=ratio("phase.run_rate", int(row["runs"]), int(row["balls"]), scale=6, unit="runs_per_over")))
        return result
