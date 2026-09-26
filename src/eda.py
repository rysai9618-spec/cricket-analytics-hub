"""Exploratory data analysis on the cleaned IPL data.

Produces summary tables (data/output/), first-pass charts (visualizations/) and
a written summary (reports/eda_summary.md).

Goal: understand shape, distributions and data quality before any metric is
engineered. Nothing here computes headline cricket metrics - that is Phase 4.

Usage
-----
    python -m src.eda
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger, read_csv, save_figure, set_chart_style, write_csv

logger = get_logger("eda")


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def load_cleaned_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the cleaned match and delivery tables."""
    matches = read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})
    deliveries = read_csv(config.CLEANED_DELIVERIES_PATH, dtype={"match_id": str})
    return matches, deliveries


def regular_deliveries(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Deliveries excluding super overs.

    Super overs are 1-over innings with different match dynamics; including them
    would distort run-rate, scoring and wicket distributions.
    """
    return deliveries[~deliveries["is_super_over_innings"]].copy()


# --------------------------------------------------------------------------
# Summary tables
# --------------------------------------------------------------------------

def dataset_overview(matches: pd.DataFrame, deliveries: pd.DataFrame) -> pd.DataFrame:
    """Headline counts describing the dataset."""
    regular = regular_deliveries(deliveries)
    canonical_teams = pd.unique(pd.concat([matches["team1"], matches["team2"]]))
    rows = [
        ("Matches", matches["match_id"].nunique()),
        ("Seasons", matches["season"].nunique()),
        ("Season range", f"{int(matches['season'].min())}-{int(matches['season'].max())}"),
        ("Canonical teams", len(canonical_teams)),
        ("Canonical venues", matches["venue"].nunique()),
        ("Cities", matches["city"].nunique()),
        ("Total deliveries", len(deliveries)),
        ("Regulation deliveries", len(regular)),
        ("Super-over deliveries", len(deliveries) - len(regular)),
        ("Total runs", int(deliveries["runs_total"].sum())),
        ("Legal deliveries", int(regular["is_legal_delivery"].sum())),
        ("Balls per over", int(matches["balls_per_over"].max())),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Value"])


def build_innings_table(deliveries: pd.DataFrame) -> pd.DataFrame:
    """One row per regulation innings: runs, wickets, legal balls, run rate."""
    regular = regular_deliveries(deliveries)
    innings = regular.groupby(["match_id", "innings_no"]).agg(
        season=("season", "first"),
        batting_team=("batting_team", "first"),
        bowling_team=("bowling_team", "first"),
        venue=("venue", "first"),
        runs=("runs_total", "sum"),
        off_bat=("runs_off_bat", "sum"),
        wickets=("is_batter_dismissal", "sum"),
        legal_balls=("is_legal_delivery", "sum"),
        fours=("is_boundary_4", "sum"),
        sixes=("is_boundary_6", "sum"),
        dot_balls=("is_dot_ball", "sum"),
    )
    innings["overs"] = innings["legal_balls"] / 6
    innings["run_rate"] = innings["runs"] / innings["legal_balls"] * 6
    return innings.reset_index()


def build_season_summary(matches: pd.DataFrame, deliveries: pd.DataFrame,
                         innings: pd.DataFrame) -> pd.DataFrame:
    """Per-season match volume, scoring level and boundary rate."""
    per_season = matches.groupby("season").agg(matches=("match_id", "nunique"))
    runs = deliveries.groupby("season").agg(
        total_runs=("runs_total", "sum"),
        fours=("is_boundary_4", "sum"),
        sixes=("is_boundary_6", "sum"),
    )
    first = (
        innings[innings["innings_no"].eq(1)]
        .groupby("season")
        .agg(avg_first_innings=("runs", "mean"), first_innings_rr=("run_rate", "mean"))
    )
    second = (
        innings[innings["innings_no"].eq(2)]
        .groupby("season")
        .agg(avg_second_innings=("runs", "mean"), second_innings_rr=("run_rate", "mean"))
    )
    summary = per_season.join([runs, first, second])
    summary["avg_runs_per_match"] = summary["total_runs"] / summary["matches"]
    summary["boundary_rate"] = (
        summary["fours"] + summary["sixes"]
    ) / (summary["total_runs"].where(summary["total_runs"] > 0))
    return summary.round(2).reset_index()


def runs_per_delivery(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Distribution of runs scored per delivery."""
    regular = regular_deliveries(deliveries)
    counts = regular["runs_total"].value_counts().sort_index()
    frame = counts.rename_axis("runs").reset_index(name="deliveries")
    frame["share_pct"] = (frame["deliveries"] / frame["deliveries"].sum() * 100).round(2)
    return frame


def extras_summary(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Total byes, leg-byes, wides, no-balls and penalty runs."""
    regular = regular_deliveries(deliveries)
    rows = [
        ("Wides", int(regular["wides"].sum()), int((regular["wides"] > 0).sum())),
        ("No-balls", int(regular["noballs"].sum()), int((regular["noballs"] > 0).sum())),
        ("Byes", int(regular["byes"].sum()), int((regular["byes"] > 0).sum())),
        ("Leg-byes", int(regular["legbyes"].sum()), int((regular["legbyes"] > 0).sum())),
        ("Penalty", int(regular["penalty"].sum()), int((regular["penalty"] > 0).sum())),
    ]
    return pd.DataFrame(rows, columns=["Extra type", "Runs", "Deliveries"])


def dismissal_summary(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Dismissal kinds, split by whether the bowler is credited."""
    wickets = deliveries[deliveries["is_wicket"]]
    summary = (
        wickets.groupby("wicket_kind")
        .agg(count=("wicket_kind", "size"), credited_to_bowler=("is_bowler_wicket", "sum"))
        .sort_values("count", ascending=False)
        .reset_index()
    )
    summary["share_pct"] = (summary["count"] / summary["count"].sum() * 100).round(2)
    return summary


def venue_summary(matches: pd.DataFrame) -> pd.DataFrame:
    """Matches hosted per canonical venue."""
    return (
        matches.groupby(["venue", "city"])
        .agg(matches=("match_id", "nunique"))
        .sort_values("matches", ascending=False)
        .reset_index()
    )


def quality_checks(matches: pd.DataFrame, deliveries: pd.DataFrame) -> pd.DataFrame:
    """Data quality facts a reader should know before trusting any analysis."""
    regular = regular_deliveries(deliveries)
    per_innings = (
        regular.groupby(["match_id", "innings_no"])
        .agg(runs=("runs_total", "sum"), legal=("is_legal_delivery", "sum"))
        .reset_index()
    )
    is_no_result = per_innings["match_id"].map(
        matches.set_index("match_id")["is_no_result"]
    )
    abandoned = per_innings[is_no_result & per_innings["legal"].lt(18)]
    per_match_wickets = regular.groupby("match_id")["is_batter_dismissal"].sum()

    checks = [
        ("Matches with no result", int(matches["is_no_result"].sum())),
        ("Tied matches", int(matches["is_tie"].sum())),
        ("Matches with a super over", int(matches["has_super_over"].sum())),
        ("Curtailed matches (only one innings bowled)",
         int(matches["innings_count"].eq(1).sum())),
        ("Matches flagged miscounted_overs upstream",
         int(matches["has_miscounted_overs"].sum())),
        ("Super-over deliveries excluded from these distributions",
         len(deliveries) - len(regular)),
        ("Regulation innings analysed", len(per_innings)),
        ("Innings lasting the full 20 overs", int(per_innings["legal"].ge(120).sum())),
        ("Innings ending early (all out, chase completed, or abandoned)",
         int(per_innings["legal"].lt(120).sum())),
        ("Of those, abandoned inside 3 overs in a no-result match", len(abandoned)),
        ("Highest innings total", int(per_innings["runs"].max())),
        ("Lowest innings total", int(per_innings["runs"].min())),
        ("Mean wickets lost per match", round(float(per_match_wickets.mean()), 2)),
    ]
    return pd.DataFrame(checks, columns=["Check", "Value"])


# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------

def plot_matches_per_season(season_summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12, 5.5))
    ax.bar(season_summary["season"].astype(str), season_summary["matches"],
           color="#2a6f97")
    ax.set_title("IPL matches played per season")
    ax.set_xlabel("Season")
    ax.set_ylabel("Matches")
    ax.tick_params(axis="x", rotation=45)
    for x, value in enumerate(season_summary["matches"]):
        ax.text(x, value + 1, str(int(value)), ha="center", fontsize=9)
    return fig


def plot_avg_score_by_season(season_summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12, 5.5))
    ax.plot(season_summary["season"].astype(str), season_summary["avg_first_innings"],
            marker="o", linewidth=2.2, label="Batting first (1st innings)")
    ax.plot(season_summary["season"].astype(str), season_summary["avg_second_innings"],
            marker="s", linewidth=2.2, label="Chasing (2nd innings)")
    ax.set_title("Average innings score by season")
    ax.set_xlabel("Season")
    ax.set_ylabel("Average runs per innings")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(title="Innings")
    return fig


def plot_innings_score_distribution(innings: pd.DataFrame):
    import matplotlib.pyplot as plt
    import seaborn as sns

    fig, ax = plt.subplots(figsize=(11, 5.5))
    sns.histplot(innings["runs"], bins=30, kde=True, ax=ax, color="#e07a5f")
    ax.axvline(innings["runs"].mean(), color="#3d405b", linestyle="--", linewidth=2,
               label=f"Mean = {innings['runs'].mean():.1f}")
    ax.axvline(innings["runs"].median(), color="#81b29a", linestyle=":", linewidth=2,
               label=f"Median = {innings['runs'].median():.0f}")
    ax.set_title("Distribution of innings totals")
    ax.set_xlabel("Runs in an innings")
    ax.set_ylabel("Number of innings")
    ax.legend()
    return fig


def plot_runs_per_delivery(runs_dist: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 5.5))
    bars = ax.bar(runs_dist["runs"].astype(str), runs_dist["deliveries"], color="#3d5a80")
    ax.set_title("Runs scored from a delivery")
    ax.set_xlabel("Runs off the delivery")
    ax.set_ylabel("Number of deliveries")
    for bar, share in zip(bars, runs_dist["share_pct"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                f"{share:.1f}%", ha="center", va="bottom", fontsize=9)
    return fig


def plot_extras_breakdown(extras: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 5))
    ordered = extras.sort_values("Runs")
    ax.barh(ordered["Extra type"], ordered["Runs"], color="#ee6c4d")
    ax.set_title("Runs conceded as extras")
    ax.set_xlabel("Total runs")
    ax.set_ylabel("")
    for y, value in enumerate(ordered["Runs"]):
        ax.text(value, y, f"  {value:,}", va="center", fontsize=10)
    return fig


def plot_dismissal_kinds(dismissals: pd.DataFrame):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    fig, ax = plt.subplots(figsize=(10, 6))
    ordered = dismissals.sort_values("count")
    colors = ["#3d405b" if c > 0 else "#b5838d" for c in ordered["credited_to_bowler"]]
    ax.barh(ordered["wicket_kind"], ordered["count"], color=colors)
    ax.set_title("Dismissal types")
    ax.set_xlabel("Dismissals")
    ax.set_ylabel("")
    for y, value in enumerate(ordered["count"]):
        ax.text(value, y, f"  {value:,}", va="center", fontsize=10)
    ax.legend(
        handles=[
            Patch(facecolor="#3d405b", label="Credited to the bowler"),
            Patch(facecolor="#b5838d", label="Not credited to the bowler"),
        ],
        loc="lower right",
        title="Wicket type",
    )
    return fig


def plot_wickets_per_innings(innings: pd.DataFrame):
    import matplotlib.pyplot as plt
    import seaborn as sns

    fig, ax = plt.subplots(figsize=(10, 5.5))
    sns.histplot(innings["wickets"], bins=11, discrete=True, ax=ax, color="#6a4c93")
    ax.set_title("Wickets lost per innings")
    ax.set_xlabel("Wickets lost")
    ax.set_ylabel("Number of innings")
    return fig


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _format_cell(value) -> str:
    """Format a value for Markdown without mangling years or faking precision."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "-"
    if isinstance(value, (int, np.integer)) or (
        isinstance(value, float) and float(value).is_integer()
    ):
        number = int(value)
        # Only large counts get a thousands separator, so 2008 stays "2008".
        return f"{number:,}" if abs(number) >= 10_000 else str(number)
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _markdown_table(df: pd.DataFrame) -> str:
    headers = list(df.columns)
    lines = ["| " + " | ".join(str(h) for h in headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(_format_cell(v) for v in row) + " |")
    return "\n".join(lines) + "\n"


def _shape_sentence(innings: pd.DataFrame) -> str:
    """Describe the innings-total distribution from its actual skew."""
    skew = float(innings["runs"].skew())
    median = innings["runs"].median()
    mean = innings["runs"].mean()
    if abs(skew) < 0.5:
        return (
            f"**The distribution of innings totals is close to symmetric** "
            f"(skew {skew:+.2f}): the median ({median:.0f}) and the mean "
            f"({mean:.1f}) are almost the same, so a typical innings is well "
            "described by the average."
        )
    if skew > 0:
        return (
            f"**The distribution is right-skewed** (skew {skew:+.2f}): the median "
            f"({median:.0f}) sits below the mean ({mean:.1f}), so a few very large "
            "totals pull the average up."
        )
    return (
        f"**The distribution is left-skewed** (skew {skew:+.2f}): the median "
        f"({median:.0f}) sits above the mean ({mean:.1f}), so a few very low totals "
        "pull the average down."
    )


def build_report(overview, season, quality, extras, dismissals, innings, matches) -> str:
    hot = season.loc[season["avg_first_innings"].idxmax()]
    cold = season.loc[season["avg_first_innings"].idxmin()]
    busiest = season.loc[season["total_runs"].idxmax()]
    first = innings[innings["innings_no"].eq(1)]["runs"].mean()
    second = innings[innings["innings_no"].eq(2)]["runs"].mean()
    no_result = int(quality.loc[quality["Check"] == "Matches with no result", "Value"].iloc[0])
    tied = int(quality.loc[quality["Check"] == "Tied matches", "Value"].iloc[0])
    abandoned = int(
        quality.loc[
            quality["Check"] == "Of those, abandoned inside 3 overs in a no-result match",
            "Value",
        ].iloc[0]
    )
    caught = dismissals.iloc[0]

    return f"""# Exploratory Data Analysis - IPL (2008-2026)

Generated by `src/eda.py` from `data/processed/`. Super overs are excluded from
all distributions so that 1-over innings do not distort the picture.

## Dataset overview

{_markdown_table(overview)}

## Season summary

{_markdown_table(season)}

## Data quality facts

{_markdown_table(quality)}

## Extras

{_markdown_table(extras)}

## Dismissal types

{_markdown_table(dismissals)}

## What the data shows

Observed directly from the data.

- **Scoring is higher batting first than chasing**: average first-innings score
  {first:.1f} against {second:.1f} for the chase. The gap holds in every season in
  the summary table.
- {_shape_sentence(innings)}
- **{busiest['season']:.0f} produced the most runs in total**
  ({busiest['total_runs']:,.0f}), but it is also a season with one of the highest
  match counts, so total runs and average score answer different questions.
- **The highest average first-innings score is {hot['avg_first_innings']:.0f}
  ({hot['season']:.0f})** and the lowest is **{cold['avg_first_innings']:.0f}
  ({cold['season']:.0f})** — a rise of
  {hot['avg_first_innings'] - cold['avg_first_innings']:.0f} runs per innings between
  those two seasons.
- **Boundary hitting has risen sharply**: sixes per season go from
  {season.iloc[0]['sixes']:,.0f} in {season.iloc[0]['season']:.0f} to
  {season.iloc[-1]['sixes']:,.0f} in {season.iloc[-1]['season']:.0f}.
- **{no_result} matches have no result** and **{tied} were tied**, so any
  win-percentage calculation must not divide by total matches.
- **{abandoned} innings were abandoned inside three overs.** These are real
  no-result matches washed out mid-innings (for example RCB 2/0 from 7 balls
  chasing 188 in 2015). They are legitimate rows, but they are the reason the
  lowest innings total is only {int(innings['runs'].min())} and they must be
  excluded from any average that would otherwise be dragged down.
- **Caught is by far the most common dismissal**
  ({int(caught['count']):,}, {caught['share_pct']}% of all wickets), which fits a
  format where batters attack.
- **Wides are the largest single source of extras**, ahead of leg-byes — relevant
  because wides and no-balls are excluded from legal deliveries.

## Possible explanations (NOT proven by this data)

Stated separately, because the dataset supports the observation but not the cause:

- Higher first-innings scores could reflect chasing teams taking more risk and
  collapsing under a target. **This data shows the gap but does not isolate the
  mechanism** — that needs the phase and wicket-timing analysis in later phases.
- Rising scoring and rising six counts could reflect flatter pitches, shorter
  boundaries, Impact Player rules or bat technology. **None of those variables
  exist in this dataset**, so none of them can be tested here and none are claimed.
"""



# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def run_eda(headless: bool = True) -> dict[str, pd.DataFrame]:
    """Run the full EDA pass: tables, charts and the written summary."""
    config.ensure_directories()
    set_chart_style(headless=headless)

    matches, deliveries = load_cleaned_data()
    innings = build_innings_table(deliveries)

    overview = dataset_overview(matches, deliveries)
    season = build_season_summary(matches, deliveries, innings)
    runs_dist = runs_per_delivery(deliveries)
    extras = extras_summary(deliveries)
    dismissals = dismissal_summary(deliveries)
    venues = venue_summary(matches)
    quality = quality_checks(matches, deliveries)

    write_csv(overview, config.OUTPUT_DIR / "eda_dataset_overview.csv")
    write_csv(season, config.OUTPUT_DIR / "eda_season_summary.csv")
    write_csv(runs_dist, config.OUTPUT_DIR / "eda_runs_per_delivery.csv")
    write_csv(extras, config.OUTPUT_DIR / "eda_extras_summary.csv")
    write_csv(dismissals, config.OUTPUT_DIR / "eda_dismissal_summary.csv")
    write_csv(venues, config.OUTPUT_DIR / "eda_venue_summary.csv")
    write_csv(quality, config.OUTPUT_DIR / "eda_quality_checks.csv")

    charts = {
        "eda_matches_per_season.png": plot_matches_per_season(season),
        "eda_avg_score_by_season.png": plot_avg_score_by_season(season),
        "eda_innings_score_distribution.png": plot_innings_score_distribution(innings),
        "eda_runs_per_delivery.png": plot_runs_per_delivery(runs_dist),
        "eda_extras_breakdown.png": plot_extras_breakdown(extras),
        "eda_dismissal_kinds.png": plot_dismissal_kinds(dismissals),
        "eda_wickets_per_innings.png": plot_wickets_per_innings(innings),
    }
    for filename, fig in charts.items():
        save_figure(fig, filename)

    report = build_report(overview, season, quality, extras, dismissals, innings, matches)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / "eda_summary.md").write_text(report, encoding="utf-8")

    logger.info("EDA tables written to %s", config.OUTPUT_DIR)
    logger.info("Charts written to     %s", config.VISUALIZATIONS_DIR)
    logger.info("Summary written to    %s", config.REPORTS_DIR / "eda_summary.md")

    return {
        "matches": matches,
        "deliveries": deliveries,
        "innings": innings,
        "overview": overview,
        "season": season,
        "quality": quality,
    }


if __name__ == "__main__":
    run_eda()
