"""Reusable player comparison: Player A against Player B.

Outputs (data/output/):
    comparison_batting_<a>_vs_<b>.csv    headline metric-by-metric table
    comparison_batting_<a>_vs_<b>_by_phase.csv
    comparison_batting_<a>_vs_<b>_by_opponent.csv
    comparison_batting_<a>_vs_<b>_by_venue.csv
    (and the same five for bowling)

The comparison is data-driven: every figure is computed from the ball-by-ball
data through the same functions the batting and bowling modules use, so a
comparison can never disagree with the career tables.

Usage
-----
    python -m src.player_analysis                       # Kohli vs Rohit demo
    python -m src.player_analysis "V Kohli" "DA Warner"
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import analysis_base as base
from src import batting_analysis as batting
from src import bowling_analysis as bowling
from src import config
from src.utils import get_logger, write_csv

logger = get_logger("compare")

DEFAULT_BATTERS = ("V Kohli", "RG Sharma")
DEFAULT_BOWLERS = ("YS Chahal", "B Kumar")


def _slug(name: str) -> str:
    return name.replace(" ", "_").replace(".", "").lower()


def compare_batters(name_a: str, name_b: str) -> dict[str, pd.DataFrame]:
    """Compare two batters across every dimension the project measures."""
    deliveries = base.load_enriched()
    squads = base.load_squads()

    innings = batting.add_innings_flags(
        batting.regular_innings(base.batting_innings_table(deliveries))
    )
    career = batting.career_batting(innings, squads)
    phases = batting.batting_by_phase(deliveries)
    opponents = batting.batting_by_opponent(innings)
    venues = batting.batting_by_venue(innings)
    situations = batting.batting_by_innings_number(innings)

    selected = career[career["batter"].isin((name_a, name_b))]
    missing = {name_a, name_b} - set(selected["batter"])
    if missing:
        raise ValueError(f"No batting record for: {', '.join(sorted(missing))}")

    # Headline metrics, phase strike rates and situational averages in one table.
    headline = selected.set_index("batter")[
        ["matches", "innings", "runs", "average", "strike_rate", "fours", "sixes",
         "fifties", "hundreds", "ducks", "highest_score", "boundary_pct", "dot_pct"]
    ].T

    for phase in ("Powerplay", "Middle", "Death"):
        rates = (
            phases[phases["batter"].isin((name_a, name_b)) & phases["phase"].eq(phase)]
            .set_index("batter")["strike_rate"]
        )
        headline.loc[f"strike_rate_{phase.lower()}"] = rates

    for situation in ("Batting first", "Chasing"):
        values = (
            situations[situations["batter"].isin((name_a, name_b))
                       & situations["situation"].eq(situation)]
            .set_index("batter")["average"]
        )
        headline.loc[f"average_{situation.lower().replace(' ', '_')}"] = values

    headline = headline.reindex(columns=[name_a, name_b])
    headline["difference"] = (
        pd.to_numeric(headline[name_a], errors="coerce")
        - pd.to_numeric(headline[name_b], errors="coerce")
    ).round(2)

    return {
        "summary": headline.reset_index(names="metric"),
        "by_phase": phases[phases["batter"].isin((name_a, name_b))].reset_index(drop=True),
        "by_opponent": opponents[opponents["batter"].isin((name_a, name_b))]
        .sort_values(["batter", "runs"], ascending=[True, False]).reset_index(drop=True),
        "by_venue": venues[venues["batter"].isin((name_a, name_b))]
        .sort_values(["batter", "runs"], ascending=[True, False]).reset_index(drop=True),
        "by_situation": situations[situations["batter"].isin((name_a, name_b))]
        .reset_index(drop=True),
    }


def compare_bowlers(name_a: str, name_b: str) -> dict[str, pd.DataFrame]:
    """Compare two bowlers across every dimension the project measures."""
    deliveries = base.load_enriched()
    squads = base.load_squads()

    innings = bowling.regular_innings(base.bowling_innings_table(deliveries))
    career = bowling.career_bowling(innings, squads)
    phases = bowling.bowling_by_phase(deliveries)
    opponents = bowling.bowling_by_opponent(innings)

    selected = career[career["bowler"].isin((name_a, name_b))]
    missing = {name_a, name_b} - set(selected["bowler"])
    if missing:
        raise ValueError(f"No bowling record for: {', '.join(sorted(missing))}")

    headline = selected.set_index("bowler")[
        ["matches", "innings", "overs", "runs_conceded", "wickets", "economy",
         "average", "strike_rate", "dot_pct", "maidens", "four_wicket_hauls",
         "five_wicket_hauls", "best_bowling"]
    ].T

    for phase in ("Powerplay", "Middle", "Death"):
        rates = (
            phases[phases["bowler"].isin((name_a, name_b)) & phases["phase"].eq(phase)]
            .set_index("bowler")["economy"]
        )
        headline.loc[f"economy_{phase.lower()}"] = rates

    headline = headline.reindex(columns=[name_a, name_b])
    headline["difference"] = (
        pd.to_numeric(headline[name_a], errors="coerce")
        - pd.to_numeric(headline[name_b], errors="coerce")
    ).round(2)

    return {
        "summary": headline.reset_index(names="metric"),
        "by_phase": phases[phases["bowler"].isin((name_a, name_b))].reset_index(drop=True),
        "by_opponent": opponents[opponents["bowler"].isin((name_a, name_b))]
        .sort_values(["bowler", "wickets"], ascending=[True, False]).reset_index(drop=True),
    }


def run_player_analysis(batters: tuple[str, str] = DEFAULT_BATTERS,
                        bowlers: tuple[str, str] = DEFAULT_BOWLERS) -> dict[str, pd.DataFrame]:
    """Produce the demo comparisons and write them out."""
    config.ensure_directories()
    written: dict[str, pd.DataFrame] = {}

    for kind, names, builder in (
        ("batting", batters, compare_batters),
        ("bowling", bowlers, compare_bowlers),
    ):
        tables = builder(*names)
        stem = f"comparison_{kind}_{_slug(names[0])}_vs_{_slug(names[1])}"
        for name, table in tables.items():
            suffix = "" if name == "summary" else f"_{name.removeprefix('by_')}"
            filename = f"{stem}{suffix}.csv"
            write_csv(table, config.OUTPUT_DIR / filename)
            written[filename] = table
            logger.info("%-58s : %s rows", filename, f"{len(table):,}")

    summary = written[f"comparison_batting_{_slug(batters[0])}_vs_{_slug(batters[1])}.csv"]
    runs = summary[summary["metric"] == "runs"].iloc[0]
    logger.info("  %s %s runs vs %s %s runs", batters[0], runs[batters[0]],
                batters[1], runs[batters[1]])
    return written


if __name__ == "__main__":
    pair_batters = DEFAULT_BATTERS
    pair_bowlers = DEFAULT_BOWLERS
    if len(sys.argv) == 3:
        pair_batters = (sys.argv[1], sys.argv[2])
    run_player_analysis(pair_batters, pair_bowlers)
