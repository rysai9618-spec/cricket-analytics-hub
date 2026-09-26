"""Catalogue of every derived metric: formula, reason and interpretation.

The project rule is that no derived number may appear without an explanation of
how it is built and how to read it. This module is the single source for that
documentation, and renders it to reports/metric_definitions.md so the report can
never drift from the code.

Usage
-----
    python -m src.metric_definitions
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger

logger = get_logger("metrics")

METRICS: list[dict[str, str]] = [
    # ---------------------------------------------------------------- batting
    {
        "category": "Batting",
        "metric": "Batting average",
        "column": "batting_summary.average",
        "formula": "runs / dismissals",
        "why": "Measures runs per completed innings, so it rewards batters who last. "
               "Dividing by dismissals (not innings) is what makes not-out innings "
               "count in the batter's favour.",
        "example": "500 runs from 20 dismissals = 25.0. A batter with 500 runs in "
                   "25 innings but only 10 dismissals averages 50.0 - they were "
                   "unbeaten half the time.",
        "source": "src/batting_analysis.py",
    },
    {
        "category": "Batting",
        "metric": "Strike rate",
        "column": "batting_summary.strike_rate",
        "formula": "runs / balls faced x 100",
        "why": "Measures scoring speed, which decides T20 matches as much as volume "
               "does. A high average with a low strike rate can be a net negative "
               "in a 20-over game.",
        "example": "60 runs from 40 balls = 150.0. Anything above roughly 140 in "
                   "this dataset is above the league norm.",
        "source": "src/batting_analysis.py",
    },
    {
        "category": "Batting",
        "metric": "Balls faced",
        "column": "batting_summary.balls_faced",
        "formula": "count of deliveries where is_ball_faced is true",
        "why": "Wides are excluded because the batter never received a legal ball. "
               "No-balls ARE counted: the batter can score and be dismissed off one, "
               "so it is a real ball faced. Getting this wrong inflates strike rate.",
        "example": "A batter on 10 off 6 who then faces a wide still shows 6 balls "
                   "faced; the wide is charged to the bowler instead.",
        "source": "src/data_cleaning.py",
    },
    {
        "category": "Batting",
        "metric": "Boundary percentage",
        "column": "batting_summary.boundary_pct",
        "formula": "(fours x 4 + sixes x 6) / runs x 100",
        "why": "Separates batters who accumulate in singles from those who score in "
               "boundaries. Two batters on the same strike rate can have very "
               "different risk profiles.",
        "example": "40 runs from 6 fours and 2 sixes = 36/40 = 90% of runs in "
                   "boundaries; the same 40 from 30 singles and a four = 10%.",
        "source": "src/batting_analysis.py",
    },
    {
        "category": "Batting",
        "metric": "Dot ball percentage (batter)",
        "column": "batting_summary.dot_pct",
        "formula": "balls faced with no run off the bat / balls faced x 100",
        "why": "Measures how often a batter consumes a delivery without scoring. "
               "This is the batter's view - a ball that went for byes is a dot for "
               "the batter but not for the bowler, which is why the two percentages "
               "differ.",
        "example": "15 dots from 40 balls faced = 37.5%. High dot% plus low strike "
                   "rate is a genuine problem in the middle overs.",
        "source": "src/feature_engineering.py",
    },
    {
        "category": "Batting",
        "metric": "Fifties, hundreds, ducks, highest score",
        "column": "batting_summary.fifties / hundreds / ducks / highest_score",
        "formula": "per-innings counts: 50-99 runs, 100+ runs, 0 runs while dismissed, "
                   "and the maximum innings score",
        "why": "Averages hide distribution. Milestones show match-winning capacity; "
               "ducks show how often a batter fails outright.",
        "example": "A batter averaging 35 with 8 fifties and 12 ducks is far more "
                   "volatile than one averaging 35 with 2 fifties and 3 ducks.",
        "source": "src/batting_analysis.py",
    },
    # ---------------------------------------------------------------- bowling
    {
        "category": "Bowling",
        "metric": "Economy rate",
        "column": "bowling_summary.economy",
        "formula": "runs conceded / legal balls x 6",
        "why": "Runs per over. Wides and no-balls are charged to the bowler AND "
               "excluded from the legal ball count, so a wayward over costs twice.",
        "example": "24 runs off 4 overs = 6.00, which is exceptional in this dataset "
                   "where the league economy is around 8.",
        "source": "src/bowling_analysis.py",
    },
    {
        "category": "Bowling",
        "metric": "Bowling average",
        "column": "bowling_summary.average",
        "formula": "runs conceded / wickets",
        "why": "The cost of each wicket taken. Pairs with economy: a bowler can be "
               "economical but rarely wicket-taking, or expensive but a strike bowler.",
        "example": "150 runs conceded for 10 wickets = 15.0 runs per wicket.",
        "source": "src/bowling_analysis.py",
    },
    {
        "category": "Bowling",
        "metric": "Bowling strike rate",
        "column": "bowling_summary.strike_rate",
        "formula": "legal balls / wickets",
        "why": "How many balls a bowler needs per wicket. In T20 the best bowlers "
               "take a wicket roughly every 15-20 balls.",
        "example": "120 balls for 8 wickets = 15.0 balls per wicket.",
        "source": "src/bowling_analysis.py",
    },
    {
        "category": "Bowling",
        "metric": "Runs conceded",
        "column": "bowling_summary.runs_conceded",
        "formula": "runs off the bat + wides + no-balls",
        "why": "Byes and leg-byes are excluded because they are not the bowler's "
               "fault. Charging them to the bowler would understate economy.",
        "example": "A delivery going for 1 bye adds to the team's total and the "
                   "batter's ball faced, but adds 0 to the bowler's figures.",
        "source": "src/data_cleaning.py",
    },
    {
        "category": "Bowling",
        "metric": "Maidens",
        "column": "bowling_summary.maidens",
        "formula": "count of complete overs (6 legal balls) conceding 0 runs",
        "why": "Rare in T20 but the clearest signal of a dominant over. It is "
               "derived rather than supplied - Cricsheet does not provide it.",
        "example": "361 maidens exist across 1,243 matches, roughly one every "
                   "three and a half matches.",
        "source": "src/analysis_base.py",
    },
    # ------------------------------------------------------------------- team
    {
        "category": "Team",
        "metric": "Win percentage",
        "column": "team_summary.win_pct",
        "formula": "wins / decided matches x 100, where decided = matches - no results",
        "why": "Dividing by total matches would punish teams for rain. No-results "
               "are excluded entirely because they are not losses.",
        "example": "60 wins from 100 matches with 5 no-results = 60/95 = 63.16%.",
        "source": "src/team_analysis.py",
    },
    {
        "category": "Team",
        "metric": "Win percentage excluding ties",
        "column": "team_summary.win_pct_excl_ties",
        "formula": "wins / (decided - ties) x 100",
        "why": "Tied matches are credited to the super-over winner, so they count "
               "as wins in win_pct. This stricter version removes them from the "
               "denominator, which matters because super-over outcomes are close "
               "to a coin toss and can flatter a record.",
        "example": "60 wins from 95 decided with 3 ties = 60/92 = 65.22%.",
        "source": "src/team_analysis.py",
    },
    {
        "category": "Team",
        "metric": "Average score, highest and lowest score",
        "column": "team_summary.avg_score / highest_score / lowest_score",
        "formula": "mean, max and min of the team's innings totals",
        "why": "Lowest score deliberately ignores innings shorter than 10 overs, "
               "otherwise a rain-abandoned 2-run innings becomes a team's 'record'.",
        "example": "The dataset's lowest raw innings is 2 runs, scored in an "
                   "abandoned no-result match, so it is excluded from records.",
        "source": "src/team_analysis.py",
    },
    {
        "category": "Team",
        "metric": "Batting first vs chasing record",
        "column": "team_batting_first_vs_chasing.csv",
        "formula": "metrics split by innings number: 1 = batting first, 2 = chasing",
        "why": "The two roles are genuinely different tasks - setting a total "
               "against defending one - and teams are often much better at one.",
        "example": "A team averaging 175 batting first but 150 chasing is likely "
                   "better at setting totals than at pacing a chase.",
        "source": "src/team_analysis.py",
    },
    # ------------------------------------------------------------------ venue
    {
        "category": "Venue",
        "metric": "Venue index and classification",
        "column": "venue_classification.venue_index / classification",
        "formula": "0.6 x (venue avg 1st-innings / league median) "
                   "+ 0.4 x (venue run rate / league median), then terciles",
        "why": "Classifies grounds from what actually happened there instead of "
               "reputation. Terciles make the labels relative to this dataset "
               "rather than fixed cut-offs that could drift.",
        "example": "An index of 1.06 sits in the top third and is labelled "
                   "Batting-friendly; below the low cut-off is Bowling-friendly. "
                   "Venues under 10 matches are left as 'Insufficient sample'.",
        "source": "src/venue_analysis.py",
    },
    {
        "category": "Venue",
        "metric": "Chasing win percentage (venue)",
        "column": "venue_summary.chasing_win_pct",
        "formula": "wins batting second / decided matches at the venue x 100",
        "why": "Directly measures whether a ground favours defending or chasing, "
               "which is the most actionable venue insight for team selection.",
        "example": "Above 50% means chasing has historically been the better bet "
                   "at that ground.",
        "source": "src/venue_analysis.py",
    },
    # ------------------------------------------------------------------ phase
    {
        "category": "Phase",
        "metric": "Phase run rate and phase share",
        "column": "phase_summary.run_rate / share_of_runs_pct",
        "formula": "runs / legal balls x 6 within each phase; share = phase runs / "
                   "total runs x 100",
        "why": "Overs 1-6, 7-15 and 16-20 are played completely differently. "
               "Aggregating them hides the single most important tactical pattern "
               "in T20 cricket.",
        "example": "In this dataset the Death overs run at about 10 runs per over "
                   "against roughly 8 in the Powerplay - a five-over difference of "
                   "around 10 runs.",
        "source": "src/phase_analysis.py",
    },
    # --------------------------------------------------------------- advanced
    {
        "category": "Advanced",
        "metric": "Consistency score",
        "column": "advanced_batting_metrics.consistency_score",
        "formula": "max(0, 1 - standard deviation of innings runs / mean innings runs)",
        "why": "The coefficient of variation inverted: 1.0 means every innings was "
               "identical, 0 means the innings varied as much as the average. It "
               "describes the SHAPE of a record, not its quality, so it is only "
               "reported after 10 innings and must be read next to the average.",
        "example": "A batter averaging 40 with an SD of 10 scores 0.75; one "
                   "averaging 40 with an SD of 30 scores 0.25. Note a batter who "
                   "always scores 8 also scores high on consistency.",
        "source": "src/advanced_metrics.py",
    },
    {
        "category": "Advanced",
        "metric": "Run contribution percentage",
        "column": "advanced_batting_metrics.run_contribution_pct",
        "formula": "player runs / team runs while the player was in the XI x 100",
        "why": "Shows how large a share of the team's scoring a player accounts for. "
               "The denominator uses team runs from the matches they were actually "
               "selected for, not the team's whole history.",
        "example": "1,200 runs while their teams scored 8,000 = 15%. In a team of "
                   "eleven that is well above an equal share of roughly 9%.",
        "source": "src/advanced_metrics.py",
    },
    {
        "category": "Advanced",
        "metric": "Team dependency",
        "column": "team_dependency.top_scorer_share_pct",
        "formula": "top scorer's runs / team total runs x 100",
        "why": "Quantifies how much a team relies on one batter. High dependency is "
               "a risk: if that player fails, the team usually loses.",
        "example": "A top scorer on 24% of team runs is carrying an unusually large "
                   "share; an even spread would be closer to 9-12%.",
        "source": "src/advanced_metrics.py",
    },
    {
        "category": "Advanced",
        "metric": "Season trend",
        "column": "advanced_batting_metrics.strike_rate_trend_per_season",
        "formula": "slope of a straight line fitted across the player's per-season "
                   "values (numpy.polyfit), so it reads as change per season",
        "why": "Separates a player who is improving from one whose career average is "
               "flattered by old seasons. It is a description of the past, not a "
               "prediction.",
        "example": "+2.5 means strike rate has been rising about 2.5 points per "
                   "season. Only fitted when the player has 3+ seasons with 3+ innings.",
        "source": "src/advanced_metrics.py",
    },
    {
        "category": "Advanced",
        "metric": "Phase contribution",
        "column": "phase_contribution.*_share_pct",
        "formula": "runs scored in a phase / the player's total runs x 100",
        "why": "Reveals role: a top-order batter scores most runs in the Powerplay, "
               "a finisher in the Death overs. It is the profile behind the average.",
        "example": "55% of runs in the Death overs with a strike rate above 180 "
                   "describes a specialist finisher.",
        "source": "src/advanced_metrics.py",
    },
]


def render_markdown() -> str:
    """Render the catalogue as Markdown grouped by category."""
    lines = [
        "# Metric Definitions\n",
        "Every derived metric in this project, with its formula, the reason it is "
        "used, and an example of how to read it. This file is generated from "
        "`src/metric_definitions.py`, so it cannot drift from the code.\n",
        "_Rule: no derived number is reported anywhere in this project without an "
        "entry here._\n",
    ]

    categories: dict[str, list[dict[str, str]]] = {}
    for metric in METRICS:
        categories.setdefault(metric["category"], []).append(metric)

    for category, items in categories.items():
        lines.append(f"\n## {category}\n")
        for item in items:
            lines.append(f"### {item['metric']}\n")
            lines.append(f"- **Where:** `{item['column']}` (from `{item['source']}`)")
            lines.append(f"- **Formula:** `{item['formula']}`")
            lines.append(f"- **Why this formula:** {item['why']}")
            lines.append(f"- **Example interpretation:** {item['example']}\n")

    lines.append(f"\n---\n\n_Total documented metrics: {len(METRICS)}._\n")
    return "\n".join(lines)


def run_metric_documentation() -> Path:
    """Write the metric definitions report."""
    config.ensure_directories()
    path = config.REPORTS_DIR / "metric_definitions.md"
    path.write_text(render_markdown(), encoding="utf-8")
    logger.info("%s metrics documented in %s", len(METRICS), path.name)
    return path


if __name__ == "__main__":
    run_metric_documentation()
