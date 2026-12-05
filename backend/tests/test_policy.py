import unittest
from pydantic import ValidationError
from backend.app.schemas import Metric, Sample, PersonId, PlayerRef, Source, Coverage
from backend.app.services.policy import methodology, withheld, BLOCKED_METRICS


class PolicyTests(unittest.TestCase):
    def test_core_allowlist_does_not_release_unknown_or_disputed_metrics(self):
        from backend.app.services.metrics import count
        from backend.app.services.policy import RELEASED_METRICS
        self.assertTrue(RELEASED_METRICS.isdisjoint(BLOCKED_METRICS))
        self.assertEqual(count("overview.matches",0,0).value,0)
        with self.assertRaises(ValidationError):
            count("unverified.custom_score",0,0)

    def test_every_disputed_metric_is_withheld_and_cannot_publish(self):
        for metric_id in BLOCKED_METRICS:
            with self.subTest(metric_id=metric_id):
                metric = withheld(metric_id, Sample(unit="matches", count=100, minimum=10))
                self.assertIsNone(metric.value)
                self.assertEqual(metric.status, "withheld")
                self.assertIsNone(metric.numerator)
                self.assertIsNone(metric.denominator)
                with self.assertRaises(ValidationError):
                    Metric[float].model_validate(metric.model_dump() | {
                        "value": 42.0, "status": "available", "reason_code": None})

    def test_nonfinite_or_unexplained_missing_values_are_rejected(self):
        metric = withheld("batting.average", Sample(unit="dismissals", count=0))
        for changes in ({"numerator": float("inf")}, {"denominator": float("nan")},
                        {"reason_code": None}, {"value": 0.0}):
            with self.assertRaises(ValidationError):
                Metric[float].model_validate(metric.model_dump() | changes)

    def test_methodology_preserves_issues_thresholds_and_scoped_release_claims(self):
        data = methodology()
        definitions = {d.metric_id: d for d in data.definitions}
        self.assertEqual({i.issue_id for i in data.issues}, {"M01", "M02", "M03", "M04"})
        self.assertIn("W - WT", definitions["team.win_pct_excl_ties"].formula)
        self.assertEqual(definitions["batting.strike_rate"].minimum_samples[0].minimum, 500)
        self.assertEqual(definitions["batting.death_strike_rate"].minimum_samples[0].minimum, 300)
        from backend.app.services.policy import RELEASED_METRICS
        self.assertEqual({d.metric_id for d in data.definitions if d.release_status == "verified"}, RELEASED_METRICS)
        self.assertTrue(all(d.release_status == "withheld" for d in data.definitions if d.issue_ids))
        self.assertEqual(definitions["venue.pooled_run_rate"].minimum_samples[0].minimum, 10)

    def test_identifier_and_unknown_provenance_constraints(self):
        with self.assertRaises(ValidationError):
            PlayerRef(person_id="1", name="fixture")
        source = Source(source_id="catalog", kind="mysql", label="fact_matches", verification="database_read")
        self.assertIsNone(source.snapshot_id)
        self.assertIsNone(source.refreshed_at)
        self.assertIsNone(source.coverage.last_match_date)
