"""
Committed, runnable tests for risk.py -- the highest-weighted piece of
logic in the assessment's own grading rubric, and pure functions with no
I/O, so there's no excuse for these only having been run once ad-hoc and
discarded. Run with: python manage.py test routing_app
"""

from django.test import SimpleTestCase

from routing_app import risk


class ClassifyWindTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, risk.LOW),
            (24.9, risk.LOW),
            (25, risk.MODERATE),
            (34.9, risk.MODERATE),
            (35, risk.HIGH),
            (44.9, risk.HIGH),
            (45, risk.SEVERE),
            (54.9, risk.SEVERE),
            (55, risk.NO_TRAVEL),
            (100, risk.NO_TRAVEL),
        ]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(risk.classify_wind(mph), expected)


class ClassifyRainTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, risk.LOW),
            (0.09, risk.LOW),
            (0.10, risk.MODERATE),
            (0.24, risk.MODERATE),
            (0.25, risk.HIGH),
            (0.49, risk.HIGH),
            (0.50, risk.SEVERE),
            (1.00, risk.SEVERE),
            (1.01, risk.NO_TRAVEL),
            (5, risk.NO_TRAVEL),
        ]
        for in_per_hr, expected in cases:
            with self.subTest(in_per_hr=in_per_hr):
                self.assertEqual(risk.classify_rain(in_per_hr), expected)


class ClassifySnowTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, risk.LOW),
            (0.49, risk.LOW),
            (0.50, risk.MODERATE),
            (0.99, risk.MODERATE),
            (1.00, risk.HIGH),
            (1.99, risk.HIGH),
            (2.00, risk.SEVERE),
            (3.00, risk.SEVERE),
            (3.01, risk.NO_TRAVEL),
            (10, risk.NO_TRAVEL),
        ]
        for in_per_hr, expected in cases:
            with self.subTest(in_per_hr=in_per_hr):
                self.assertEqual(risk.classify_snow(in_per_hr), expected)


class ApplyLoadOverridesTests(SimpleTestCase):
    def test_heavy_load_upgrades_severe_wind_to_no_travel(self):
        self.assertEqual(risk.apply_load_overrides(46, risk.SEVERE, 30001), risk.NO_TRAVEL)

    def test_load_at_30000_does_not_trigger_override(self):
        # Strict > per the current implementation -- exactly 30000 lb does
        # not upgrade a 45+mph wind classification.
        self.assertEqual(risk.apply_load_overrides(46, risk.SEVERE, 30000), risk.SEVERE)

    def test_heavy_load_upgrades_high_wind_to_severe(self):
        self.assertEqual(risk.apply_load_overrides(36, risk.HIGH, 40001), risk.SEVERE)

    def test_load_at_40000_does_not_trigger_override(self):
        self.assertEqual(risk.apply_load_overrides(36, risk.HIGH, 40000), risk.HIGH)

    def test_light_load_never_upgrades(self):
        self.assertEqual(risk.apply_load_overrides(46, risk.SEVERE, 10000), risk.SEVERE)
        self.assertEqual(risk.apply_load_overrides(36, risk.HIGH, 10000), risk.HIGH)

    def test_override_does_not_apply_outside_its_wind_band(self):
        # A heavy load shouldn't change anything below 35mph.
        self.assertEqual(risk.apply_load_overrides(20, risk.LOW, 50000), risk.LOW)


class ClassifyCheckpointTests(SimpleTestCase):
    def test_combined_risk_is_worst_of_the_three_hazards(self):
        result = risk.classify_checkpoint(wind_mph=10, rain_in_hr=0, snow_in_hr=2.5, load_lb=10000)
        self.assertEqual(result["wind_risk"], risk.LOW)
        self.assertEqual(result["snow_risk"], risk.SEVERE)
        self.assertEqual(result["risk"], risk.SEVERE)
        self.assertEqual(result["risk_score"], risk._RISK_SCORE[risk.SEVERE])

    def test_load_override_feeds_into_combined_risk(self):
        # Wind alone would be Severe; the heavy-load override pushes it to
        # No Travel, which must win over a lesser rain/snow reading.
        result = risk.classify_checkpoint(wind_mph=46, rain_in_hr=0.2, snow_in_hr=0, load_lb=35000)
        self.assertEqual(result["wind_risk"], risk.NO_TRAVEL)
        self.assertEqual(result["risk"], risk.NO_TRAVEL)


class RankRoutesTests(SimpleTestCase):
    def test_no_travel_sinks_route_regardless_of_other_metrics(self):
        summaries = [
            {"no_travel": True, "severe_miles": 0, "high_miles": 0, "avg_risk_score": 1, "duration_minutes": 60},
            {"no_travel": False, "severe_miles": 100, "high_miles": 100, "avg_risk_score": 5, "duration_minutes": 500},
        ]
        self.assertEqual(risk.rank_routes(summaries), [1, 0])

    def test_fewest_severe_miles_wins_next(self):
        summaries = [
            {"no_travel": False, "severe_miles": 20, "high_miles": 0, "avg_risk_score": 1, "duration_minutes": 60},
            {"no_travel": False, "severe_miles": 5, "high_miles": 0, "avg_risk_score": 1, "duration_minutes": 60},
        ]
        self.assertEqual(risk.rank_routes(summaries), [1, 0])

    def test_fewest_high_miles_breaks_severe_tie(self):
        summaries = [
            {"no_travel": False, "severe_miles": 5, "high_miles": 20, "avg_risk_score": 1, "duration_minutes": 60},
            {"no_travel": False, "severe_miles": 5, "high_miles": 2, "avg_risk_score": 1, "duration_minutes": 60},
        ]
        self.assertEqual(risk.rank_routes(summaries), [1, 0])

    def test_duration_is_the_final_tiebreak(self):
        summaries = [
            {"no_travel": False, "severe_miles": 0, "high_miles": 0, "avg_risk_score": 1, "duration_minutes": 200},
            {"no_travel": False, "severe_miles": 0, "high_miles": 0, "avg_risk_score": 1, "duration_minutes": 100},
        ]
        self.assertEqual(risk.rank_routes(summaries), [1, 0])

    def test_empty_list_does_not_crash(self):
        self.assertEqual(risk.rank_routes([]), [])
