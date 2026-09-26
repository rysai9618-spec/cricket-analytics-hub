"""Run the entire Cricket Analytics Hub pipeline end to end.

    raw JSON  ->  loader  ->  cleaning  ->  feature engineering
              ->  EDA  ->  batting / bowling / team / venue / phase
              ->  player comparison  ->  advanced metrics  ->  charts
              ->  documentation

Each step is a function in src/, so this script only sequences them - there is
no analytics logic here.

Usage
-----
    python scripts/run_pipeline.py                 # full run
    python scripts/run_pipeline.py --skip-download # data already on disk
    python scripts/run_pipeline.py --fast          # skip EDA and comparisons
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.download_data import ensure_dataset
from scripts.validate_dataset import main as validate_main
from src import advanced_metrics, batting_analysis, bowling_analysis
from src import data_cleaning, data_loader, eda, feature_engineering
from src import metric_definitions, phase_analysis, player_analysis
from src import team_analysis, venue_analysis, visualizations
from src.utils import get_logger

logger = get_logger("pipeline")


def build_steps(skip_download: bool, fast: bool) -> list[tuple[str, callable]]:
    """Return the ordered pipeline steps, honouring the requested skips."""
    steps: list[tuple[str, callable]] = []

    if not skip_download:
        steps.append(("Download raw dataset", lambda: ensure_dataset()))

    steps.append(("Validate raw dataset", lambda: validate_main() or None))
    steps.append(("Load JSON into raw tables", data_loader.run_loader))
    steps.append(("Clean and validate", data_cleaning.run_cleaning))
    steps.append(("Engineer features", feature_engineering.run_feature_engineering))

    if not fast:
        steps.append(("Exploratory data analysis", eda.run_eda))

    steps += [
        ("Batting metrics", batting_analysis.run_batting_analysis),
        ("Bowling metrics", bowling_analysis.run_bowling_analysis),
        ("Team metrics", team_analysis.run_team_analysis),
        ("Venue metrics", venue_analysis.run_venue_analysis),
        ("Phase metrics", phase_analysis.run_phase_analysis),
    ]

    if not fast:
        steps.append(("Player comparison", player_analysis.run_player_analysis))

    steps += [
        ("Advanced metrics", advanced_metrics.run_advanced_metrics),
        ("Charts", visualizations.run_visualizations),
        ("Metric documentation", metric_definitions.run_metric_documentation),
    ]
    return steps


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-download", action="store_true",
                        help="assume the raw dataset is already present")
    parser.add_argument("--fast", action="store_true",
                        help="skip EDA charts and the player comparison demo")
    args = parser.parse_args()

    steps = build_steps(args.skip_download, args.fast)
    started = time.perf_counter()
    failures = 0

    for position, (label, action) in enumerate(steps, start=1):
        logger.info("[%s/%s] %s", position, len(steps), label)
        step_started = time.perf_counter()
        try:
            action()
        except Exception as error:  # keep going, but make the failure loud
            failures += 1
            logger.error("  FAILED: %s: %s", type(error).__name__, error)
        else:
            logger.info("  done in %.1fs", time.perf_counter() - step_started)

    elapsed = time.perf_counter() - started
    if failures:
        logger.error("Pipeline finished with %s failed step(s) in %.1fs", failures, elapsed)
        return 1
    logger.info("Pipeline completed: %s steps in %.1fs", len(steps), elapsed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
