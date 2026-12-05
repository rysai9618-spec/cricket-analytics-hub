"""Venue counts and explicitly distinct scoring quantities; no normalization method."""
from sqlalchemy import select, func, bindparam, union_all, literal, cast, String

from .catalog import matches, venues, CatalogRepository, match_predicates
from .analytics import d, AnalyticsRepository
from .teams import validate_fixtures, explorer_version, metric_page
from ..errors import APIError
from ..schemas import (VenueRef, VenueMetrics, VenueRow, VenueProfile, VenueReference,
                       VenueCollection, Sample)
from ..services.metrics import count, ratio
from ..services.policy import withheld


def reference(query, season=None):
    applied = query.applied().model_copy(update={"venue_id": []})
    if season is not None:
        applied = applied.model_copy(update={"season": [season]})
    return VenueReference(reference_filters=applied)


def venue_metrics(n, score, first):
    sample = Sample(unit="matches", count=n, minimum=10)
    return VenueMetrics(matches=explorer_version(count("venue.matches", n, n)),
        average_first_innings_score=explorer_version(ratio("venue.average_first_innings_score",
            int(first.get("runs", 0)), int(first.get("innings", 0)), unit="runs", minimum=10,
            sample_unit="matches", sample_count=n)),
        pooled_run_rate=explorer_version(ratio("venue.pooled_run_rate", int(score.get("runs", 0)),
            int(score.get("balls", 0)), scale=6, unit="runs_per_over", minimum=10,
            sample_unit="matches", sample_count=n)),
        chasing_win_pct=withheld("venue.chasing_win_pct", sample, reason_code="OUTCOME_RATE_NOT_RELEASED"),
        venue_index=withheld("venue.venue_index", sample, "relative_index", reason_code="M04_REMAINS_UNRESOLVED"),
        classification=withheld("venue.classification", sample, "classification", reason_code="M04_REMAINS_UNRESOLVED"))


class VenueRepository:
    def __init__(self, session):
        self.session = session

    def identity(self, venue_id):
        rows = self.session.select(select(venues).where(venues.c.venue_id == bindparam("focal_venue")), {"focal_venue": venue_id})
        if not rows:
            raise APIError(404, "NOT_FOUND", "The requested venue does not exist.")
        row = rows[0]
        return VenueRef(venue_id=row["venue_id"], name=row["venue_name"], city=row["city"])

    def population(self, query, focal=None):
        CatalogRepository(self.session).validate_ids(query)
        conditions, params = match_predicates(query)
        if focal is not None:
            conditions.append(matches.c.venue_id == bindparam("focal_venue"))
            params["focal_venue"] = focal
        selected = select(matches).where(*conditions).cte("venue_matches")
        validate_fixtures(self.session, selected, params)
        reg = select(d, selected.c.season, selected.c.venue_id).select_from(
            d.join(selected, d.c.match_id == selected.c.match_id)).where(d.c.is_super_over == 0).cte("venue_regulation")
        return selected, reg, params

    def rollups(self, selected, reg, params):
        def groups(source, aggregate):
            statement = select(source.c.season, source.c.venue_id, *aggregate).group_by(source.c.venue_id, source.c.season)
            result = {}
            for row in self.session.select(statement, params):
                result[("season", str(row["season"]), row["venue_id"])] = dict(row)
                total = result.setdefault(("total", "", row["venue_id"]), {})
                for field in row.keys() - {"season", "venue_id"}:
                    total[field] = total.get(field, 0) + int(row[field])
            return result
        counts = groups(selected, [func.count().label("matches")])
        scores = groups(reg, [func.sum(reg.c.runs_total).label("runs"), func.sum(reg.c.is_legal_delivery).label("balls")])
        first = select(reg.c.match_id, reg.c.season, reg.c.venue_id, func.sum(reg.c.runs_total).label("runs"))
        first = first.where(reg.c.innings_no == 1).group_by(reg.c.match_id, reg.c.season, reg.c.venue_id).cte("venue_first_innings")
        first_scores = groups(first, [func.sum(first.c.runs).label("runs"), func.count().label("innings")])
        return counts, scores, first_scores

    def collection(self, query):
        selected, reg, params = self.population(query)
        counts, scores, first = self.rollups(selected, reg, params)
        identities = {row["venue_id"]: row for row in self.session.select(select(venues))}
        rows = []
        for key, record in counts.items():
            if key[0] != "total":
                continue
            if key[2] not in identities:
                raise APIError(503, "DATA_INCONSISTENT", "A selected fixture has no venue identity.")
            identity = identities[key[2]]
            rows.append(VenueRow(venue=VenueRef(venue_id=identity["venue_id"], name=identity["venue_name"], city=identity["city"]),
                                 metrics=venue_metrics(int(record["matches"]), scores.get(key, {}), first.get(key, {}))))
        page = metric_page(rows, query, lambda row: row.venue.venue_id)
        return VenueCollection(items=page.items, pagination=page.pagination, reference=reference(query))

    def profile(self, venue_id, query):
        venue = self.identity(venue_id)
        selected, reg, params = self.population(query, venue_id)
        counts, scores, first = self.rollups(selected, reg, params)
        key = ("total", "", venue_id)
        seasons = []
        for season_key, record in sorted(counts.items(), key=lambda item: (item[0][0], item[0][1])):
            if season_key[0] != "season":
                continue
            season = int(season_key[1])
            seasons.append({"season": season,
                "metrics": venue_metrics(int(record["matches"]), scores.get(season_key, {}), first.get(season_key, {})),
                "reference": reference(query, season)})
        phases = AnalyticsRepository(self.session).phases_for_population(reg, params)
        match_count = int(counts.get(key, {}).get("matches", 0))
        for phase in phases:
            phase.run_rate = explorer_version(ratio("phase.run_rate", int(phase.runs.value), int(phase.legal_balls.value),
                scale=6, unit="runs_per_over", minimum=10, sample_unit="matches", sample_count=match_count))
        return VenueProfile(venue=venue,
            metrics=venue_metrics(int(counts.get(key, {}).get("matches", 0)), scores.get(key, {}), first.get(key, {})),
            seasons=sorted(seasons, key=lambda row: row["season"]),
            phases=phases, reference=reference(query))
