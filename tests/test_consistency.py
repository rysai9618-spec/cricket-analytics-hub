r"""Cross-artifact consistency tests.

Run with:
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v

Two ideas are checked:

1. the analysis CSVs in data/output/ reconcile with the processed deliveries
   they were built from (so a chart and its source cannot silently diverge);
2. when MySQL is reachable, the database aggregates match the CSVs (so the SQL
   layer and the Python layer agree).

The database tests skip cleanly when no server is available.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import read_csv


class OutputConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.enriched = read_csv(
            config.ENRICHED_DELIVERIES_PATH, dtype={"match_id": str},
            usecols=["match_id", "innings_no", "is_super_over_innings", "runs_off_bat",
                     "runs_total", "is_legal_delivery", "is_bowler_wicket",
                     "is_batter_dismissal", "phase"],
        )
        cls.matches = read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})
        cls.regulation = cls.enriched[~cls.enriched["is_super_over_innings"]]

    def test_batting_runs_reconcile(self) -> None:
        batting = read_csv(config.OUTPUT_DIR / "batting_summary.csv")
        self.assertEqual(int(batting["runs"].sum()), int(self.regulation["runs_off_bat"].sum()))

    def test_bowling_balls_and_wickets_reconcile(self) -> None:
        bowling = read_csv(config.OUTPUT_DIR / "bowling_summary.csv")
        self.assertEqual(int(bowling["balls"].sum()), int(self.regulation["is_legal_delivery"].sum()))
        self.assertEqual(int(bowling["wickets"].sum()), int(self.regulation["is_bowler_wicket"].sum()))

    def test_team_summary_win_pct_recomputes(self) -> None:
        summary = read_csv(config.OUTPUT_DIR / "team_summary.csv").set_index("team")
        pair = self.matches[["match_id", "team1", "team2", "winner", "is_tie", "is_no_result"]]
        log = pd.concat([
            pair.rename(columns={"team1": "team", "team2": "opponent"}),
            pair.rename(columns={"team2": "team", "team1": "opponent"}),
        ], ignore_index=True)
        log["won"] = log["winner"].eq(log["team"])
        log["decided"] = ~log["is_no_result"].astype(bool)
        record = log.groupby("team").agg(matches=("match_id", "nunique"),
                                         won=("won", "sum"), decided=("decided", "sum"))
        recomputed = (record["won"] / record["decided"] * 100).round(2)
        for team, value in recomputed.items():
            self.assertAlmostEqual(value, summary.loc[team, "win_pct"], places=1, msg=team)

    def test_team_summary_innings_total(self) -> None:
        summary = read_csv(config.OUTPUT_DIR / "team_summary.csv")
        self.assertEqual(int(summary["innings_batted"].sum()), len(self.regulation.groupby(["match_id", "innings_no"])))

    def test_phase_summary_run_rate_recomputes(self) -> None:
        phase = read_csv(config.OUTPUT_DIR / "phase_summary.csv").set_index("phase")
        grouped = self.regulation.groupby("phase").agg(
            runs=("runs_total", "sum"), balls=("is_legal_delivery", "sum"))
        for name, row in grouped.iterrows():
            self.assertAlmostEqual(row["runs"] / row["balls"] * 6, phase.loc[name, "run_rate"], places=2)

    def test_output_files_exist_and_are_non_empty(self) -> None:
        for name in ("batting_summary.csv", "bowling_summary.csv", "team_summary.csv",
                     "venue_classification.csv", "phase_summary.csv",
                     "advanced_batting_metrics.csv", "team_dependency.csv"):
            path = config.OUTPUT_DIR / name
            self.assertTrue(path.exists(), name)
            self.assertGreater(path.stat().st_size, 0, name)

    def test_venue_index_defined_for_regular_grounds(self) -> None:
        venues = read_csv(config.OUTPUT_DIR / "venue_classification.csv")
        large = venues[venues["matches"] >= 10]
        self.assertTrue(bool(large["venue_index"].notna().all()))


class DatabaseConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            from sqlalchemy import create_engine, text
            engine = create_engine(config.sqlalchemy_url(), pool_pre_ping=True)
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as error:  # server down, no credentials, no database
            raise unittest.SkipTest(f"MySQL not available: {type(error).__name__}")
        cls.engine = engine

    def _scalar(self, sql: str):
        from sqlalchemy import text
        with self.engine.connect() as connection:
            return connection.execute(text(sql)).scalar_one()

    def test_fact_counts_match_csv(self) -> None:
        self.assertEqual(int(self._scalar("SELECT COUNT(*) FROM fact_deliveries")),
                         len(read_csv(config.ENRICHED_DELIVERIES_PATH, dtype={"match_id": str},
                                      usecols=["match_id"])))
        self.assertEqual(int(self._scalar("SELECT COUNT(*) FROM fact_matches")),
                         len(read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str},
                                      usecols=["match_id"])))

    def test_db_aggregates_match_csv(self) -> None:
        batting = read_csv(config.OUTPUT_DIR / "batting_summary.csv")
        self.assertEqual(int(self._scalar("SELECT SUM(runs) FROM agg_batting_summary")),
                         int(batting["runs"].sum()))
        bowling = read_csv(config.OUTPUT_DIR / "bowling_summary.csv")
        self.assertEqual(int(self._scalar("SELECT SUM(wickets) FROM agg_bowling_summary")),
                         int(bowling["wickets"].sum()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
