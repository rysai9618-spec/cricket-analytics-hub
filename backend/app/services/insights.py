"""Bounded descriptive templates from released observations, never generated explanations."""
from ..schemas import Insight, Insights
from ..repositories.analytics import AnalyticsRepository
from ..repositories.catalog import CatalogRepository


def observed_insights(session, query):
    overview = AnalyticsRepository(session).overview(query)
    coverage = CatalogRepository(session).coverage()
    common = {"scope": query.applied(), "coverage": coverage, "source_ids": ["analytics"]}
    if not overview.totals.matches.value:
        return Insights(items=[])
    items = [Insight(title="Recorded fixture coverage",
        text=f"The selected records contain {int(overview.totals.matches.value):,} fixtures and {int(overview.totals.regulation_runs.value):,} regulation runs, including recorded extras and no-result scoring. Super-over runs are excluded.",
        metric_ids=["overview.matches", "overview.regulation_runs"], **common)]
    phases = [phase for phase in overview.phases if phase.run_rate.status == "available"]
    if phases:
        maximum = max(phase.run_rate.value for phase in phases)
        leaders = [phase.phase for phase in phases if phase.run_rate.value == maximum]
        items.append(Insight(title="Observed phase scoring",
            text=f"In this selection, {', '.join(leaders)} {'has' if len(leaders)==1 else 'share'} the highest displayed pooled regulation scoring rate: {maximum:.2f} runs per six legal deliveries. This is a descriptive comparison of the selected records.",
            metric_ids=["phase.run_rate"], **common))
    seasons = [season for season in overview.seasons if season.pooled_run_rate.status == "available"]
    if len(seasons) >= 2:
        first, last = seasons[0], seasons[-1]
        items.append(Insight(title="Observed season endpoints",
            text=f"The first and last selected observed seasons, {first.season} and {last.season}, have pooled regulation scoring rates of {first.pooled_run_rate.value:.2f} and {last.pooled_run_rate.value:.2f} runs per six legal deliveries. This is historical description, not a forecast or a causal claim.",
            metric_ids=["overview.pooled_run_rate"], **common))
    return Insights(items=items)
