"""Focused behavior tests; constructed inputs are isolated test fixtures only."""
import unittest
from pydantic import ValidationError
from backend.app.queries import BattingQuery, BowlingQuery
from backend.app.services.metrics import ratio
from backend.app.services.policy import BLOCKED_METRICS, RELEASED_METRICS


class AnalyticsTests(unittest.TestCase):
    def test_qualification_boundaries_and_zero_denominators(self):
        for balls, status in ((0,"undefined"),(499,"insufficient_sample"),(500,"available")):
            metric=ratio("batting.strike_rate",0,balls,scale=100,unit="runs_per_100_balls_faced",minimum=500,sample_unit="balls_faced")
            self.assertEqual(metric.status,status)
            self.assertEqual(metric.value,0 if status=="available" else None)

    def test_boundary_share_qualifies_on_balls_not_runs(self):
        metric=ratio("batting.boundary_run_pct",0,1,unit="percent",minimum=500,sample_unit="balls_faced",sample_count=500)
        self.assertEqual(metric.status,"available")
        self.assertEqual(metric.sample.count,500)

    def test_phase_strike_rate_remains_withheld(self):
        metric=ratio("batting.strike_rate",0,500,unit="runs_per_100_balls_faced",blocked=True)
        self.assertEqual(metric.status,"withheld");self.assertIsNone(metric.value)
        self.assertIsNone(metric.numerator);self.assertIsNone(metric.denominator)

    def test_query_thresholds_cannot_be_lowered(self):
        for create in (lambda:BattingQuery(min_balls_faced=499),lambda:BowlingQuery(min_wickets=29),
                       lambda:BowlingQuery(view="qualified_rate",sort="wickets"),
                       lambda:BattingQuery(opponent_id=1)):
            with self.assertRaises(ValidationError):create()
        self.assertEqual(BattingQuery(phase=["death"],min_balls_faced=300).phase,["death"])
        self.assertEqual(BattingQuery.model_validate({"innings_no":["2"]}).innings_no,[2])

    def test_publication_allowlist_excludes_all_disputed_fields(self):
        self.assertFalse(RELEASED_METRICS & BLOCKED_METRICS)
