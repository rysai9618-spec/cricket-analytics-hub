"""Final analytical charts from the data/output tables.

Pipeline position:  data/output/*.csv  ->  visualizations/*.png

The EDA pass (``src/eda.py``) describes the dataset; this module visualises the
*findings* - the batting, bowling, team, venue and phase metrics produced in
Phase 4. Every chart is read straight from ``data/output/`` so it can never
disagree with the CSVs it is drawn from.

Charts are titled, labelled and legended, and saved as PNG into
``visualizations/``. Radar/spider charts are deliberately avoided for
cross-player comparison because they distort by area; grouped bars and scatters
are used instead.

Usage
-----
    python -m src.visualizations
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger, read_csv, save_figure, set_chart_style

logger = get_logger("visualizations")

# One consistent palette across every chart.
BLUE = "#2a6f97"
ORANGE = "#e07a5f"
GREEN = "#81b29a"
PURPLE = "#6a4c93"
INK = "#3d405b"

PHASE_COLORS = {"Powerplay": BLUE, "Middle": ORANGE, "Death": PURPLE}
CLASS_COLORS = {
    "Batting-friendly": ORANGE,
    "Balanced": GREEN,
    "Bowling-friendly": BLUE,
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def _short(label: str, width: int = 34) -> str:
    """Trim a long venue/team label so it fits on an axis."""
    label = str(label)
    return label if len(label) <= width else label[: width - 1] + "\u2026"


def _label_hbars(ax, values, labels, pad_fraction: float = 0.015) -> None:
    """Write a text label at the end of each horizontal bar and pad the axis."""
    values = list(values)
    span = max(values) if values else 1.0
    for y, (value, text) in enumerate(zip(values, labels)):
        ax.text(value + span * pad_fraction, y, text, va="center", fontsize=9)
    ax.set_xlim(0, span * 1.20)


def _load(filename: str) -> pd.DataFrame:
    return read_csv(config.OUTPUT_DIR / filename)


# --------------------------------------------------------------------------
# Batting
# --------------------------------------------------------------------------

def plot_top_run_scorers(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary.nlargest(15, "runs").sort_values("runs")
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.barh(data["batter"], data["runs"], color=BLUE)
    labels = [f"{runs:,}  (SR {sr:.1f})"
              for runs, sr in zip(data["runs"], data["strike_rate"])]
    _label_hbars(ax, data["runs"], labels)
    ax.set_title("Leading IPL run scorers")
    ax.set_xlabel("Career runs")
    ax.set_ylabel("")
    return fig


def plot_top_strike_rates(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary[summary["balls_faced"] >= 500].nlargest(15, "strike_rate").sort_values("strike_rate")
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.barh(data["batter"], data["strike_rate"], color=ORANGE)
    _label_hbars(ax, data["strike_rate"], [f"{sr:.1f}" for sr in data["strike_rate"]])
    ax.set_title("Fastest scorers (minimum 500 balls faced)")
    ax.set_xlabel("Strike rate (runs per 100 balls)")
    ax.set_ylabel("")
    return fig


def plot_boundary_vs_dot(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary[summary["runs"] >= 1000]
    fig, ax = plt.subplots(figsize=(11, 7))
    scatter = ax.scatter(
        data["boundary_pct"], data["dot_pct"],
        s=data["runs"] / 25, c=data["strike_rate"], cmap="viridis",
        alpha=0.85, edgecolor="white", linewidth=0.6,
    )
    fig.colorbar(scatter, ax=ax, label="Strike rate")
    for row in data.nlargest(6, "runs").itertuples():
        ax.annotate(row.batter, (row.boundary_pct, row.dot_pct),
                    fontsize=9, xytext=(5, 4), textcoords="offset points")
    ax.set_title("Boundary reliance vs dot-ball rate (1,000+ career runs)")
    ax.set_xlabel("Share of runs scored in boundaries (%)")
    ax.set_ylabel("Dot-ball percentage (%)")
    ax.grid(True, alpha=0.3)
    return fig


def plot_batting_phase_strike_rates(by_phase: pd.DataFrame):
    import matplotlib.pyplot as plt

    totals = by_phase.groupby("batter")["runs"].sum()
    top = totals.nlargest(8).index
    order = (by_phase.drop_duplicates("phase").sort_values("phase_order")["phase"].tolist())
    pivot = by_phase[by_phase["batter"].isin(top)].pivot_table(
        index="batter", columns="phase", values="strike_rate", aggfunc="sum"
    ).loc[top, order]

    x = np.arange(len(pivot))
    width = 0.26
    fig, ax = plt.subplots(figsize=(12, 6))
    for offset, phase in enumerate(order):
        ax.bar(x + (offset - 1) * width, pivot[phase], width,
               label=phase, color=PHASE_COLORS.get(phase, BLUE))
    ax.set_xticks(x)
    ax.set_xticklabels(pivot.index, rotation=35, ha="right")
    ax.set_title("Phase-by-phase strike rate - leading run scorers")
    ax.set_ylabel("Strike rate")
    ax.set_xlabel("")
    ax.legend(title="Phase")
    return fig


def plot_consistency_vs_average(advanced: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = advanced[advanced["consistency_score"].notna() & advanced["innings"].ge(10)]
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.scatter(data["mean_runs"], data["consistency_score"],
               s=30 + data["innings"] * 1.5, c=GREEN, alpha=0.75,
               edgecolor="white", linewidth=0.6)
    for row in data.nlargest(5, "consistency_score").itertuples():
        ax.annotate(row.batter, (row.mean_runs, row.consistency_score),
                    fontsize=9, xytext=(5, 4), textcoords="offset points")
    ax.set_title("Consistency vs scoring rate (10+ innings)")
    ax.set_xlabel("Mean runs per innings")
    ax.set_ylabel("Consistency score  (1 - coefficient of variation)")
    ax.grid(True, alpha=0.3)
    return fig


# --------------------------------------------------------------------------
# Bowling
# --------------------------------------------------------------------------

def plot_top_wicket_takers(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary.nlargest(15, "wickets").sort_values("wickets")
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.barh(data["bowler"], data["wickets"], color=INK)
    labels = [f"{w}  (econ {e:.2f})" for w, e in zip(data["wickets"], data["economy"])]
    _label_hbars(ax, data["wickets"], labels)
    ax.set_title("Leading IPL wicket takers")
    ax.set_xlabel("Career wickets")
    ax.set_ylabel("")
    return fig


def plot_economy_vs_strike_rate(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary[summary["wickets"] >= 30]
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.scatter(data["strike_rate"], data["economy"],
               s=data["wickets"] * 1.2, c=ORANGE, alpha=0.75,
               edgecolor="white", linewidth=0.6)
    for row in data.nsmallest(5, "economy").itertuples():
        ax.annotate(row.bowler, (row.strike_rate, row.economy),
                    fontsize=9, xytext=(5, 4), textcoords="offset points")
    ax.set_title("Economy vs strike rate (30+ wickets)")
    ax.set_xlabel("Bowling strike rate (balls per wicket)")
    ax.set_ylabel("Economy (runs per over)")
    ax.grid(True, alpha=0.3)
    return fig


def plot_bowling_phase_economy(by_phase: pd.DataFrame):
    import matplotlib.pyplot as plt

    totals = by_phase.groupby("bowler")["wickets"].sum()
    top = totals.nlargest(8).index
    order = by_phase.drop_duplicates("phase").sort_values("phase_order")["phase"].tolist()
    pivot = by_phase[by_phase["bowler"].isin(top)].pivot_table(
        index="bowler", columns="phase", values="economy", aggfunc="sum"
    ).loc[top, order]

    x = np.arange(len(pivot))
    width = 0.26
    fig, ax = plt.subplots(figsize=(12, 6))
    for offset, phase in enumerate(order):
        ax.bar(x + (offset - 1) * width, pivot[phase], width,
               label=phase, color=PHASE_COLORS.get(phase, BLUE))
    ax.set_xticks(x)
    ax.set_xticklabels(pivot.index, rotation=35, ha="right")
    ax.set_title("Phase-by-phase economy - leading wicket takers")
    ax.set_ylabel("Economy (runs per over)")
    ax.set_xlabel("")
    ax.legend(title="Phase")
    return fig


# --------------------------------------------------------------------------
# Team
# --------------------------------------------------------------------------

def plot_team_win_percentage(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary.sort_values("win_pct")
    y = np.arange(len(data))
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.barh(y, data["win_pct"], color=BLUE, label="Win % (all decided matches)")
    ax.scatter(data["win_pct_excl_ties"], y, color=ORANGE, zorder=3, s=45,
               label="Win % (ties excluded)")
    for yi, value in zip(y, data["win_pct"]):
        ax.text(value + 1.0, yi, f"{value:.1f}%", va="center", fontsize=9)
    ax.set_yticks(y)
    ax.set_yticklabels(data["team"])
    ax.set_xlim(0, data["win_pct"].max() * 1.18)
    ax.set_title("Win percentage by franchise")
    ax.set_xlabel("Win percentage of decided matches")
    ax.set_ylabel("")
    ax.legend(loc="lower right")
    return fig


def plot_team_batting_first_vs_chasing(by_situation: pd.DataFrame):
    import matplotlib.pyplot as plt

    pivot = by_situation.pivot(index="team", columns="situation", values="win_pct")
    pivot = pivot.sort_values("Batting first")
    y = np.arange(len(pivot))
    height = 0.38
    fig, ax = plt.subplots(figsize=(11, 8))
    ax.barh(y + height / 2, pivot["Batting first"], height, label="Batting first", color=BLUE)
    ax.barh(y - height / 2, pivot["Chasing"], height, label="Chasing", color=ORANGE)
    ax.axvline(50, color=INK, linestyle="--", linewidth=1.2)
    ax.set_yticks(y)
    ax.set_yticklabels(pivot.index)
    ax.set_title("Batting first vs chasing - win percentage")
    ax.set_xlabel("Win percentage")
    ax.set_ylabel("")
    ax.legend(title="Role")
    return fig


def plot_team_dependency(dependency: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = dependency.sort_values("top_scorer_share_pct")
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.barh(data["team"], data["top_scorer_share_pct"], color=PURPLE)
    labels = [f"{share:.1f}%  ({player})"
              for share, player in zip(data["top_scorer_share_pct"], data["top_scorer"])]
    _label_hbars(ax, data["top_scorer_share_pct"], labels)
    ax.set_title("Reliance on the leading run scorer")
    ax.set_xlabel("Top scorer's share of the team's runs (%)")
    ax.set_ylabel("")
    return fig


# --------------------------------------------------------------------------
# Venue
# --------------------------------------------------------------------------

def plot_venue_batting_index(classification: pd.DataFrame):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    data = classification[classification["matches"] >= 10].sort_values("venue_index")
    colors = [CLASS_COLORS.get(c, INK) for c in data["classification"]]
    fig, ax = plt.subplots(figsize=(12, 10))
    ax.barh([_short(v) for v in data["venue"]], data["venue_index"], color=colors)
    ax.axvline(1.0, color=INK, linestyle="--", linewidth=1.2)
    for y, (index, matches) in enumerate(zip(data["venue_index"], data["matches"])):
        ax.text(index + 0.003, y, f"{index:.3f}  ({int(matches)} m)", va="center", fontsize=8.5)
    ax.set_xlim(0, data["venue_index"].max() * 1.22)
    ax.set_title("Venue batting index  (higher = more batting-friendly)")
    ax.set_xlabel("0.6 x relative first-innings score + 0.4 x relative run rate")
    ax.set_ylabel("")
    ax.legend(handles=[Patch(facecolor=c, label=name) for name, c in CLASS_COLORS.items()],
              title="Classification", loc="lower right")
    return fig


def plot_venue_chasing_win_pct(classification: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = classification[classification["matches"] >= 10].sort_values("chasing_win_pct")
    fig, ax = plt.subplots(figsize=(12, 9))
    ax.barh([_short(v) for v in data["venue"]], data["chasing_win_pct"], color=GREEN)
    ax.axvline(50, color=INK, linestyle="--", linewidth=1.2)
    for y, value in enumerate(data["chasing_win_pct"]):
        ax.text(value + 0.8, y, f"{value:.1f}%", va="center", fontsize=9)
    ax.set_xlim(0, data["chasing_win_pct"].max() * 1.15)
    ax.set_title("Chasing win percentage by venue (10+ matches)")
    ax.set_xlabel("Win percentage when batting second")
    ax.set_ylabel("")
    return fig


def plot_venue_score_vs_run_rate(classification: pd.DataFrame):
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    data = classification[classification["matches"] >= 10]
    fig, ax = plt.subplots(figsize=(11, 7))
    for name, group in data.groupby("classification"):
        ax.scatter(group["avg_first_innings"], group["avg_run_rate"],
                   s=group["matches"] * 3, label=name,
                   color=CLASS_COLORS.get(name, INK), alpha=0.8,
                   edgecolor="white", linewidth=0.6)
    ax.set_title("First-innings score vs scoring rate by venue (10+ matches)")
    ax.set_xlabel("Average first-innings score")
    ax.set_ylabel("Average run rate (runs per over)")
    ax.grid(True, alpha=0.3)
    ax.legend(title="Classification")
    return fig


# --------------------------------------------------------------------------
# Phase
# --------------------------------------------------------------------------

def plot_phase_run_rate(summary: pd.DataFrame):
    import matplotlib.pyplot as plt

    data = summary.sort_values("phase_order")
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.bar(data["phase"], data["run_rate"],
           color=[PHASE_COLORS.get(p, BLUE) for p in data["phase"]])
    for x, (rate, share, dot) in enumerate(
        zip(data["run_rate"], data["share_of_runs_pct"], data["dot_pct"])
    ):
        ax.text(x, rate + 0.1, f"{rate:.2f} rpo\n{share:.0f}% of runs\n{dot:.0f}% dots",
                ha="center", va="bottom", fontsize=9.5)
    ax.set_ylim(0, data["run_rate"].max() * 1.30)
    ax.set_title("Scoring rate by phase")
    ax.set_ylabel("Run rate (runs per over)")
    ax.set_xlabel("Phase")
    return fig


def plot_phase_run_rate_by_season(by_season: pd.DataFrame):
    import matplotlib.pyplot as plt

    order = by_season.drop_duplicates("phase").sort_values("phase_order")["phase"].tolist()
    fig, ax = plt.subplots(figsize=(12, 6.5))
    for phase in order:
        group = by_season[by_season["phase"] == phase].sort_values("season")
        ax.plot(group["season"], group["run_rate"], marker="o", linewidth=2.2,
                label=phase, color=PHASE_COLORS.get(phase, BLUE))
    ax.set_title("Phase run rate by season")
    ax.set_xlabel("Season")
    ax.set_ylabel("Run rate (runs per over)")
    ax.legend(title="Phase")
    return fig


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def run_visualizations(headless: bool = True) -> dict[str, Path]:
    """Build and save every chart, returning filename -> path."""
    config.ensure_directories()
    set_chart_style(headless=headless)

    batting = _load("batting_summary.csv")
    batting_phase = _load("batting_by_phase.csv")
    bowling = _load("bowling_summary.csv")
    bowling_phase = _load("bowling_by_phase.csv")
    teams = _load("team_summary.csv")
    team_situation = _load("team_batting_first_vs_chasing.csv")
    dependency = _load("team_dependency.csv")
    venues = _load("venue_classification.csv")
    phase = _load("phase_summary.csv")
    phase_season = _load("phase_by_season.csv")
    advanced = _load("advanced_batting_metrics.csv")

    charts = {
        "batting_top_run_scorers.png": plot_top_run_scorers(batting),
        "batting_top_strike_rates.png": plot_top_strike_rates(batting),
        "batting_boundary_vs_dot.png": plot_boundary_vs_dot(batting),
        "batting_phase_strike_rates.png": plot_batting_phase_strike_rates(batting_phase),
        "batting_consistency_vs_average.png": plot_consistency_vs_average(advanced),
        "bowling_top_wicket_takers.png": plot_top_wicket_takers(bowling),
        "bowling_economy_vs_strike_rate.png": plot_economy_vs_strike_rate(bowling),
        "bowling_phase_economy.png": plot_bowling_phase_economy(bowling_phase),
        "team_win_percentage.png": plot_team_win_percentage(teams),
        "team_batting_first_vs_chasing.png": plot_team_batting_first_vs_chasing(team_situation),
        "team_dependency.png": plot_team_dependency(dependency),
        "venue_batting_index.png": plot_venue_batting_index(venues),
        "venue_chasing_win_pct.png": plot_venue_chasing_win_pct(venues),
        "venue_score_vs_run_rate.png": plot_venue_score_vs_run_rate(venues),
        "phase_run_rate.png": plot_phase_run_rate(phase),
        "phase_run_rate_by_season.png": plot_phase_run_rate_by_season(phase_season),
    }

    saved: dict[str, Path] = {}
    for filename, fig in charts.items():
        saved[filename] = save_figure(fig, filename)

    logger.info("%s charts written to %s", len(saved), config.VISUALIZATIONS_DIR)
    return saved


if __name__ == "__main__":
    run_visualizations()
