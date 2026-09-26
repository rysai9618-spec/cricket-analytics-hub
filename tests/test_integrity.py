r"""Data-quality tests for the cleaning layer.

Run with:
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v

These assert the cricket rules enforced in src/data_cleaning.py and
src/feature_engineering.py. They are offline (they read data/processed/), so they
run without MySQL.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import read_csv

EXPECTED_MATCHES = 1243
EXPECTED_DELIVERIES = 295_732
EXPECTED_SUPER_OVER_DELIVERIES = 175


class CleaningInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.matches = read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})
        cls.deliveries = read_csv(config.CLEANED_DELIVERIES_PATH, dtype={"match_id": str})
        cls.squads = read_csv(config.CLEANED_SQUADS_PATH, dtype={"match_id": str})
        cls.players = read_csv(config.PLAYERS_DIM_PATH, dtype={"person_id": str})

    def test_row_counts_preserved(self) -> None:
        self.assertEqual(len(self.matches), EXPECTED_MATCHES)
        self.assertEqual(len(self.deliveries), EXPECTED_DELIVERIES)

    def test_total_runs_arithmetic(self) -> None:
        bad = ~self.deliveries["runs_total"].eq(
            self.deliveries["runs_off_bat"] + self.deliveries["runs_extras"]
        )
        self.assertEqual(int(bad.sum()), 0)

    def test_bowler_runs_exclude_byes_and_legbyes(self) -> None:
        expected = (self.deliveries["runs_off_bat"]
                    + self.deliveries["wides"]
                    + self.deliveries["noballs"])
        self.assertEqual(int((~self.deliveries["bowler_runs"].eq(expected)).sum()), 0)

    def test_legal_delivery_rule(self) -> None:
        expected = self.deliveries["wides"].eq(0) & self.deliveries["noballs"].eq(0)
        self.assertTrue(bool(self.deliveries["is_legal_delivery"].eq(expected).all()))

    def test_wickets_name_the_dismissed_player(self) -> None:
        wickets = self.deliveries[self.deliveries["is_wicket"]]
        self.assertEqual(int(wickets["player_out"].isna().sum()), 0)

    def test_batter_dismissals_reconcile_with_wickets(self) -> None:
        retired_hurt = int(self.deliveries["wicket_kind"].eq("retired hurt").sum())
        self.assertEqual(
            int(self.deliveries["is_batter_dismissal"].sum()) + retired_hurt,
            int(self.deliveries["is_wicket"].sum()),
        )

    def test_run_outs_are_never_bowler_wickets(self) -> None:
        bad = self.deliveries["is_bowler_wicket"] & self.deliveries["wicket_kind"].eq("run out")
        self.assertEqual(int(bad.sum()), 0)

    def test_delivery_natural_key_is_unique(self) -> None:
        dupes = self.deliveries.duplicated(subset=["match_id", "innings_no", "delivery_seq"])
        self.assertEqual(int(dupes.sum()), 0)

    def test_every_delivery_references_a_known_match(self) -> None:
        orphan = ~self.deliveries["match_id"].isin(self.matches["match_id"])
        self.assertEqual(int(orphan.sum()), 0)

    def test_participants_resolve_to_ids(self) -> None:
        for column in ("batter_id", "bowler_id", "non_striker_id"):
            self.assertEqual(int(self.deliveries[column].isna().sum()), 0, column)

    def test_season_span(self) -> None:
        self.assertEqual((int(self.matches["season"].min()), int(self.matches["season"].max())),
                         (2008, 2026))

    def test_second_innings_carries_a_target(self) -> None:
        second = self.deliveries[self.deliveries["innings_no"].eq(2)]
        self.assertTrue(bool(second["target"].notna().any()))

    def test_batting_team_is_one_of_the_fixture(self) -> None:
        valid = (self.deliveries["batting_team"].eq(self.deliveries["team1"])
                 | self.deliveries["batting_team"].eq(self.deliveries["team2"]))
        self.assertTrue(bool(valid.all()))

    def test_player_dimension_keys_and_names_are_unique(self) -> None:
        self.assertTrue(self.players["person_id"].is_unique)
        self.assertTrue(self.players["player_name"].is_unique)


class FeatureEngineeredFlags(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.enriched = read_csv(
            config.ENRICHED_DELIVERIES_PATH, dtype={"match_id": str},
            usecols=["match_id", "innings_no", "over_no", "phase", "phase_order",
                     "is_super_over_innings", "is_chase"],
        )

    def test_over_numbers_are_in_range(self) -> None:
        self.assertGreaterEqual(int(self.enriched["over_no"].min()), 1)
        self.assertLessEqual(int(self.enriched["over_no"].max()), 20)

    def test_phase_matches_its_over_range(self) -> None:
        expected = {}
        for phase, (low, high) in config.PHASE_BOUNDARIES.items():
            expected[phase] = self.enriched["over_no"].between(low, high)
        for phase, mask in expected.items():
            self.assertTrue(bool(self.enriched.loc[mask, "phase"].eq(phase).all()), phase)

    def test_phase_order_is_consistent(self) -> None:
        mapping = self.enriched.drop_duplicates("phase").set_index("phase")["phase_order"]
        self.assertEqual(mapping.to_dict(), {"Powerplay": 1, "Middle": 2, "Death": 3})

    def test_super_over_flag_is_constant_within_an_innings(self) -> None:
        per_innings = self.enriched.groupby(["match_id", "innings_no"])["is_super_over_innings"].nunique()
        self.assertEqual(int(per_innings.max()), 1)

    def test_super_over_delivery_count(self) -> None:
        self.assertEqual(int(self.enriched["is_super_over_innings"].sum()),
                         EXPECTED_SUPER_OVER_DELIVERIES)

    def test_chase_flag_matches_second_innings(self) -> None:
        regulation = self.enriched[~self.enriched["is_super_over_innings"]]
        self.assertTrue(bool(regulation["is_chase"].eq(regulation["innings_no"].eq(2)).all()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
