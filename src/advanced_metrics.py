"""Advanced Data Analyst metrics with explicit, documented formulas.

Outputs (data/output/):
    advanced_batting_metrics.csv
    advanced_bowling_metrics.csv
    team_dependency.csv
    phase_contribution.csv

Every metric here is derived, so each one carries its formula and reasoning in
``src/metric_definitions.py`` and in reports/metric_definitions.md. Nothing is a
black box and nothing is a made-up score.

Definitions used
----------------
    consistency_score  = max(0, 1 - std(innings runs) / mean(innings runs))
        The coefficient of variation, inverted. 1.0 means every innings was
        identical; 0 means the innings varied as much as the average. Needs
        MIN_INNINGS innings before it is reported at all, because it is unstable
        on small samples. It measures *shape*, not quality - a batter who always
        scores 8 is perfectly consistent and consistently poor - so it must be
        read next to the batting average, never instead of it.

    run_contribution_pct = player runs / team runs while in the XI * 100
    team_dependency      = top scorer's runs / team runs * 100
    trend_per_season     = slope of a straight line fitted to a season series
        Fitted with numpy.polyfit over the seasons the player appeared in, so it
        is "change per season", not a prediction.

Usage
-----
    python -m src.advanced_metrics
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import analysis_base as base
from src import batting_analysis as batting
from src import bowling_analysis as bowling
from src import config
from src.utils import get_logger, write_csv

logger = get_logger("advanced")

MIN_INNINGS = 10
MIN_SEASONS_FOR_TREND = 3


def _slope(series_x: pd.Series, series_y: pd.Series) -> float:
    """Slope of a straight line fitted to the points, NaN when not fittable."""
    if len(series_x) < MIN_SEASONS_FOR_TREND or series_y.isna().any():
        return np.nan
    return float(np.polyfit(series_x.astype(float), series_y.astype(float), 1)[0])


def consistency_scores(innings: pd.DataFrame) -> pd.DataFrame:
    """Consistency of scoring across innings, with the innings count shown."""
    stats = innings.groupby(["player_id", "batter"], as_index=False).agg(
        innings=("runs", "size"),
        mean_runs=("runs", "mean"),
        sd_runs=("runs", "std"),
    )
    stats["mean_runs"] = stats["mean_runs"].round(2)
    stats["sd_runs"] = stats["sd_runs"].round(2)
    stats["consistency_score"] = (
        1 - base.safe_divide(stats["sd_runs"], stats["mean_runs"])
    ).clip(lower=0).round(3)
    stats.loc[stats["innings"] < MIN_INNINGS, "consistency_score"] = np.nan
    return stats


def run_contribution(innings: pd.DataFrame, squads: pd.DataFrame,
                     team_innings: pd.DataFrame) -> pd.DataFrame:
    """Share of the team's runs scored by a player while they were in the XI."""
    xi = squads[["match_id", "person_id", "team"]].rename(columns={"person_id": "player_id"})
    team_runs = team_innings.groupby(["match_id", "team"], as_index=False)["runs"].sum()
    xi_runs = xi.merge(team_runs, on=["match_id", "team"], how="left")

    opportunity = xi_runs.groupby("player_id", as_index=False).agg(
        team_runs_while_playing=("runs", "sum"),
        matches_in_xi=("match_id", "nunique"),
    )
    player_runs = innings.groupby("player_id", as_index=False)["runs"].sum()

    result = opportunity.merge(player_runs, on="player_id", how="left")
    result["runs"] = result["runs"].fillna(0)
    result["run_contribution_pct"] = base.safe_divide(
        result["runs"], result["team_runs_while_playing"], 100.0
    ).round(2)
    return base.attach_player_name(result, "player_id", "batter")


def phase_contribution(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Where each batter scores their runs across the three phases."""
    phases = batting.batting_by_phase(deliveries)
    pivoted = phases.pivot_table(
        index=["player_id", "batter"], columns="phase", values="runs",
        aggfunc="sum", fill_value=0,
    )
    strike_rates = phases.pivot_table(
        index=["player_id", "batter"], columns="phase", values="strike_rate",
        aggfunc="sum",
    )
    result = pivoted.reset_index()
    for phase in ("Powerplay", "Middle", "Death"):
        if phase not in result.columns:
            result[phase] = 0
        result[f"{phase.lower()}_share_pct"] = base.safe_divide(
            result[phase], result[["Powerplay", "Middle", "Death"]].sum(axis=1), 100.0
        ).round(2)
        if phase in strike_rates.columns:
            result[f"{phase.lower()}_strike_rate"] = result["player_id"].map(
                strike_rates[phase]
            )
    result = result.rename(
        columns={"Powerplay": "powerplay_runs", "Middle": "middle_runs", "Death": "death_runs"}
    )
    return result.sort_values("powerplay_runs", ascending=False).reset_index(drop=True)


def batting_trends(innings: pd.DataFrame) -> pd.DataFrame:
    """Change per season in strike rate and in runs per innings."""
    by_season = batting.batting_by_season(innings)
    by_season = by_season[by_season["innings"] >= 3]

    records = []
    for (player_id, batter), group in by_season.groupby(["player_id", "batter"]):
        group = group.sort_values("season")
        records.append({
            "player_id": player_id,
            "batter": batter,
            "seasons": len(group),
            "strike_rate_trend_per_season": round(
                _slope(group["season"], group["strike_rate"]), 3
            ),
            "runs_per_innings_trend_per_season": round(
                _slope(group["season"], group["runs"] / group["innings"]), 3
            ),
        })
    return pd.DataFrame(records)


def bowling_trends(innings: pd.DataFrame) -> pd.DataFrame:
    """Change per season in economy."""
    by_season = bowling.bowling_by_season(innings)
    by_season = by_season[by_season["innings"] >= 3]

    records = []
    for (player_id, bowler), group in by_season.groupby(["player_id", "bowler"]):
        group = group.sort_values("season")
        records.append({
            "player_id": player_id,
            "bowler": bowler,
            "seasons": len(group),
            "economy_trend_per_season": round(_slope(group["season"], group["economy"]), 3),
            "wickets_per_innings": round(
                group["wickets"].sum() / group["innings"].sum(), 3
            ),
        })
    return pd.DataFrame(records)


def team_dependency(innings: pd.DataFrame) -> pd.DataFrame:
    """How concentrated a team's scoring is in its leading batters."""
    per_player = innings.groupby(
        ["batting_team", "player_id", "batter"], as_index=False
    )["runs"].sum()
    per_player["rank_in_team"] = per_player.groupby("batting_team")["runs"].rank(
        method="first", ascending=False
    )

    team_total = per_player.groupby("batting_team", as_index=False)["runs"].sum().rename(
        columns={"runs": "team_runs"}
    )
    top_one = (
        per_player[per_player["rank_in_team"].eq(1)]
        .rename(columns={"runs": "top_scorer_runs", "batter": "top_scorer"})[
            ["batting_team", "top_scorer", "top_scorer_runs"]
        ]
    )
    top_three = (
        per_player[per_player["rank_in_team"].le(3)]
        .groupby("batting_team", as_index=False)["runs"].sum()
        .rename(columns={"runs": "top_three_runs"})
    )
    batters_used = per_player.groupby("batting_team", as_index=False).agg(
        batters_used=("player_id", "nunique")
    )

    result = (
        team_total.merge(top_one, on="batting_team", how="left")
        .merge(top_three, on="batting_team", how="left")
        .merge(batters_used, on="batting_team", how="left")
        .rename(columns={"batting_team": "team"})
    )
    result["top_scorer_share_pct"] = base.safe_divide(
        result["top_scorer_runs"], result["team_runs"], 100.0
    ).round(2)
    result["top_three_share_pct"] = base.safe_divide(
        result["top_three_runs"], result["team_runs"], 100.0
    ).round(2)
    return result.sort_values("top_scorer_share_pct", ascending=False).reset_index(drop=True)


def run_advanced_metrics() -> dict[str, pd.DataFrame]:
    """Build and persist the advanced metric tables."""
    config.ensure_directories()
    deliveries = base.load_enriched()
    squads = base.load_squads()
    matches = base.load_matches()

    batting_innings = batting.add_innings_flags(
        batting.regular_innings(base.batting_innings_table(deliveries))
    )
    bowling_innings = bowling.regular_innings(base.bowling_innings_table(deliveries))
    team_innings = base.team_innings_table(deliveries, matches)

    bat_advanced = (
        consistency_scores(batting_innings)
        .merge(run_contribution(batting_innings, squads, team_innings),
               on=["player_id", "batter"], how="left")
        .merge(batting_trends(batting_innings), on=["player_id", "batter"], how="left")
        .sort_values("runs", ascending=False)
        .reset_index(drop=True)
    )
    bat_advanced = bat_advanced[[
        "player_id", "batter", "innings", "runs", "mean_runs", "sd_runs",
        "consistency_score", "matches_in_xi", "team_runs_while_playing",
        "run_contribution_pct", "seasons", "strike_rate_trend_per_season",
        "runs_per_innings_trend_per_season",
    ]]

    bow_advanced = bowling_trends(bowling_innings).sort_values(
        "economy_trend_per_season"
    ).reset_index(drop=True)

    tables = {
        "advanced_batting_metrics.csv": bat_advanced,
        "advanced_bowling_metrics.csv": bow_advanced,
        "team_dependency.csv": team_dependency(batting_innings),
        "phase_contribution.csv": phase_contribution(deliveries),
    }
    for filename, table in tables.items():
        write_csv(table, config.OUTPUT_DIR / filename)
        logger.info("%-34s : %s rows", filename, f"{len(table):,}")

    qualified = bat_advanced.dropna(subset=["consistency_score"]).nlargest(
        1, "consistency_score"
    )
    if len(qualified):
        row = qualified.iloc[0]
        logger.info("  most consistent (min %s innings): %s at %.3f over %s innings",
                    MIN_INNINGS, row["batter"], row["consistency_score"], row["innings"])

    dependency = tables["team_dependency.csv"].iloc[0]
    logger.info("  most dependent team: %s - %s scores %.2f%% of their runs",
                dependency["team"], dependency["top_scorer"],
                dependency["top_scorer_share_pct"])
    return tables


if __name__ == "__main__":
    run_advanced_metrics()
