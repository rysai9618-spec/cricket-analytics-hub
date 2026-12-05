"""Core table descriptions, match filtering and real-source pagination."""
from sqlalchemy import table, column, select, func, or_, bindparam

from ..errors import APIError
from ..schemas import Coverage, FilterOptions, MatchRow, TeamRef, VenueRef, Page, Pagination
from ..queries import MatchScope, MatchQuery

matches = table("fact_matches", *map(column, (
    "match_id", "season", "match_date", "venue_id", "team1_id", "team2_id",
    "winner_id", "result_type", "is_tie", "is_no_result", "has_super_over", "method", "margin_runs", "margin_wickets")))
teams = table("dim_teams", column("team_id"), column("team_name"))
venues = table("dim_venues", column("venue_id"), column("venue_name"), column("city"))


def match_predicates(query: MatchScope):
    predicates, parameters = [], {}
    for key, col in (("season", matches.c.season), ("venue_id", matches.c.venue_id),
                     ("result_type", matches.c.result_type)):
        value = getattr(query, key)
        if value:
            predicates.append(col.in_(bindparam(key, expanding=True)))
            parameters[key] = value
    if query.team_id:
        team_list = bindparam("team_id", expanding=True)
        predicates.append(or_(matches.c.team1_id.in_(team_list), matches.c.team2_id.in_(team_list)))
        parameters["team_id"] = query.team_id
    for key, comparison in (("date_from", matches.c.match_date.__ge__),
                            ("date_to", matches.c.match_date.__le__)):
        if getattr(query, key) is not None:
            predicates.append(comparison(bindparam(key)))
            parameters[key] = getattr(query, key)
    return predicates, parameters


class CatalogRepository:
    def __init__(self, session):
        self.session = session

    def validate_ids(self, query):
        for key, relation, key_column in (("team_id", teams, teams.c.team_id),
                                           ("venue_id", venues, venues.c.venue_id)):
            requested = getattr(query, key)
            if requested:
                rows = self.session.select(select(key_column).where(
                    key_column.in_(bindparam("ids", expanding=True))), {"ids": requested})
                if {row[key] for row in rows} != set(requested):
                    raise APIError(422, "INVALID_QUERY", "An entity filter contains an unknown identifier.")

    def coverage(self):
        row = self.session.select(select(func.min(matches.c.match_date).label("first_match_date"),
                                         func.max(matches.c.match_date).label("last_match_date")))[0]
        return Coverage.model_validate(dict(row))

    def filters(self, query: MatchScope):
        self.validate_ids(query)
        conditions, params = match_predicates(query)
        selected = select(matches).where(*conditions).cte("selected_matches")
        season_rows = self.session.select(select(selected.c.season).distinct().order_by(selected.c.season), params)
        team_rows = self.session.select(select(teams).where(or_(
            teams.c.team_id.in_(select(selected.c.team1_id)),
            teams.c.team_id.in_(select(selected.c.team2_id)))).order_by(teams.c.team_name, teams.c.team_id), params)
        venue_rows = self.session.select(select(venues).where(
            venues.c.venue_id.in_(select(selected.c.venue_id))).order_by(venues.c.venue_name, venues.c.venue_id), params)
        return FilterOptions(seasons=[r["season"] for r in season_rows],
            teams=[TeamRef(team_id=r["team_id"], name=r["team_name"]) for r in team_rows],
            venues=[VenueRef(venue_id=r["venue_id"], name=r["venue_name"], city=r["city"]) for r in venue_rows])

    def list_matches(self, query: MatchQuery):
        self.validate_ids(query)
        conditions, params = match_predicates(query)
        total = self.session.select(select(func.count().label("total")).select_from(matches).where(*conditions), params)[0]["total"]
        pages = (total + query.page_size - 1) // query.page_size
        pagination = Pagination(page=query.page, page_size=query.page_size,
            total_items=total, total_pages=pages, has_next=query.page < pages,
            has_previous=total > 0 and query.page > 1)
        if query.page > pages:
            return Page[MatchRow](items=[], pagination=pagination)
        t1, t2, winner = teams.alias("t1"), teams.alias("t2"), teams.alias("winner")
        relation = (matches.join(venues, matches.c.venue_id == venues.c.venue_id)
                    .join(t1, matches.c.team1_id == t1.c.team_id)
                    .join(t2, matches.c.team2_id == t2.c.team_id)
                    .outerjoin(winner, matches.c.winner_id == winner.c.team_id))
        statement = select(matches, venues.c.venue_name, venues.c.city,
            t1.c.team_name.label("team1_name"), t2.c.team_name.label("team2_name"),
            winner.c.team_name.label("winner_name")).select_from(relation).where(*conditions)
        order = matches.c.match_date.asc() if query.order == "asc" else matches.c.match_date.desc()
        statement = statement.order_by(order, matches.c.match_id.asc()).limit(
            bindparam("page_size")).offset(bindparam("offset"))
        params.update(page_size=query.page_size, offset=(query.page - 1) * query.page_size)
        rows = self.session.select(statement, params)
        if len(rows) != min(query.page_size, total - params["offset"]):
            raise APIError(503, "DATA_INCONSISTENT", "Required match joins could not be reconciled.")
        items = []
        for row in rows:
            if (row["result_type"] not in ("win", "tie", "no_result")
                or row["is_tie"] not in (0, 1) or row["is_no_result"] not in (0, 1)
                or row["has_super_over"] not in (0, 1)
                or bool(row["is_tie"]) != (row["result_type"] == "tie")
                or bool(row["is_no_result"]) != (row["result_type"] == "no_result")
                or (row["result_type"] == "win" and row["winner_id"] is None)
                or (row["result_type"] == "no_result" and row["winner_id"] is not None)
                or row["team1_id"] == row["team2_id"]):
                raise APIError(503, "DATA_INCONSISTENT", "Recorded match flags are inconsistent.")
            if row["winner_id"] is not None and (row["winner_name"] is None or row["winner_id"] not in (row["team1_id"], row["team2_id"])):
                raise APIError(503, "DATA_INCONSISTENT", "A recorded match outcome is inconsistent.")
            items.append(MatchRow(match_id=row["match_id"], season=row["season"], match_date=row["match_date"],
                venue=VenueRef(venue_id=row["venue_id"], name=row["venue_name"], city=row["city"]),
                team1=TeamRef(team_id=row["team1_id"], name=row["team1_name"]),
                team2=TeamRef(team_id=row["team2_id"], name=row["team2_name"]),
                winner=TeamRef(team_id=row["winner_id"], name=row["winner_name"]) if row["winner_id"] is not None else None,
                regulation_result=row["result_type"], has_super_over=bool(row["has_super_over"]),
                method=row["method"], margin_runs=row["margin_runs"], margin_wickets=row["margin_wickets"]))
        return Page[MatchRow](items=items, pagination=pagination)
