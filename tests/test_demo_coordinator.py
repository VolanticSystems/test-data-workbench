"""Tests for core.demo_coordinator."""

import pytest
import tempfile
import json
from pathlib import Path

from test_data_workbench.core.demo_coordinator import DemoCoordinator, DemoFeature
from test_data_workbench.core.feature_flags import FeatureFlags
from test_data_workbench.core.models import DemoScenario, DemoStatus


class TestDemoCoordinator:

    @pytest.fixture
    def coordinator(self):
        return DemoCoordinator()

    # -- Initialization -----------------------------------------------------

    def test_initial_features(self, coordinator):
        assert len(coordinator.demo_features) == 6
        assert "schema_analysis" in coordinator.demo_features
        assert "generator_creation" in coordinator.demo_features
        assert "rapid_deployment" in coordinator.demo_features
        assert "team_templates" in coordinator.demo_features
        assert "defensive_fallbacks" in coordinator.demo_features
        assert "live_api" in coordinator.demo_features

    def test_all_features_start_untested(self, coordinator):
        for feature in coordinator.demo_features.values():
            assert feature.status == "untested"

    def test_uses_safe_mode_by_default(self, coordinator):
        # Default constructor uses FeatureFlags.safe_mode()
        assert coordinator.feature_flags.is_enabled("basic_generation")

    def test_custom_feature_flags(self):
        flags = FeatureFlags()
        coordinator = DemoCoordinator(flags)
        assert coordinator.feature_flags is flags

    # -- prepare_fallback_demos ---------------------------------------------

    def test_prepare_returns_scenarios(self, coordinator):
        scenarios = coordinator.prepare_fallback_demos()
        assert len(scenarios) >= 1  # At minimum, the emergency scenario
        assert isinstance(scenarios[0], DemoScenario)

    def test_emergency_scenario_always_present(self, coordinator):
        scenarios = coordinator.prepare_fallback_demos()
        last = scenarios[-1]
        assert "emergency" in last.name.lower()
        assert last.required_features == []

    def test_scenarios_stored_on_coordinator(self, coordinator):
        scenarios = coordinator.prepare_fallback_demos()
        assert coordinator.fallback_scenarios == scenarios

    # -- validate_demo_readiness --------------------------------------------

    def test_readiness_returns_demo_status(self, coordinator):
        coordinator.prepare_fallback_demos()
        status = coordinator.validate_demo_readiness()
        assert isinstance(status, DemoStatus)

    def test_confidence_score_in_range(self, coordinator):
        coordinator.prepare_fallback_demos()
        status = coordinator.validate_demo_readiness()
        assert 0 <= status.confidence_score <= 1.0

    def test_fallback_plan_always_exists(self, coordinator):
        coordinator.prepare_fallback_demos()
        status = coordinator.validate_demo_readiness()
        assert status.fallback_plan is not None

    # -- get_demo_report ----------------------------------------------------

    def test_report_has_required_keys(self, coordinator):
        coordinator.prepare_fallback_demos()
        report = coordinator.get_demo_report()
        assert "timestamp" in report
        assert "overall_readiness" in report
        assert "recommended_scenario" in report
        assert "feature_status" in report
        assert "available_scenarios" in report
        assert "recommendations" in report

    def test_report_feature_status_complete(self, coordinator):
        coordinator.prepare_fallback_demos()
        report = coordinator.get_demo_report()
        for feature_name in coordinator.demo_features:
            assert feature_name in report["feature_status"]

    def test_report_recommendations_not_empty(self, coordinator):
        coordinator.prepare_fallback_demos()
        report = coordinator.get_demo_report()
        assert len(report["recommendations"]) > 0

    # -- _generate_recommendations ------------------------------------------

    def test_recommendations_high_confidence(self, coordinator):
        coordinator.prepare_fallback_demos()
        status = DemoStatus(
            ready_scenarios=[], blocked_scenarios=[],
            fallback_plan=None, confidence_score=0.9,
        )
        recs = coordinator._generate_recommendations(status)
        assert any("excellent" in r.lower() for r in recs)

    def test_recommendations_low_confidence(self, coordinator):
        coordinator.prepare_fallback_demos()
        status = DemoStatus(
            ready_scenarios=[], blocked_scenarios=[],
            fallback_plan=None, confidence_score=0.2,
        )
        recs = coordinator._generate_recommendations(status)
        assert any("emergency" in r.lower() for r in recs)

    # -- export_demo_plan ---------------------------------------------------

    def test_export_creates_file(self, coordinator):
        coordinator.prepare_fallback_demos()
        with tempfile.TemporaryDirectory() as temp_dir:
            out_file = Path(temp_dir) / "demo_plan.json"
            result = coordinator.export_demo_plan(out_file)
            assert result.exists()
            with open(result) as f:
                data = json.load(f)
            assert "overall_readiness" in data

    # -- _test_feature covers -----------------------------------------------

    def test_test_feature_sets_status(self, coordinator):
        feature = coordinator.demo_features["team_templates"]
        coordinator._test_feature(feature)
        assert feature.status in ("ready", "partial", "broken")
        assert len(feature.test_results) > 0

    def test_test_defensive_fallbacks(self, coordinator):
        feature = coordinator.demo_features["defensive_fallbacks"]
        coordinator._test_feature(feature)
        # Status should be set (not "untested")
        assert feature.status in ("ready", "broken", "partial")

    def test_test_team_templates(self, coordinator):
        feature = coordinator.demo_features["team_templates"]
        coordinator._test_feature(feature)
        assert feature.status in ("ready", "partial")

    # -- Demo data creators -------------------------------------------------

    def test_full_demo_data(self, coordinator):
        data = coordinator._create_full_demo_data()
        assert "demo_database" in data
        assert "expected_tables" in data

    def test_core_demo_data(self, coordinator):
        data = coordinator._create_core_demo_data()
        assert "demo_database" in data

    def test_concept_demo_data(self, coordinator):
        data = coordinator._create_concept_demo_data()
        assert "presentation_mode" in data

    def test_emergency_demo_data(self, coordinator):
        data = coordinator._create_emergency_demo_data()
        assert data["presentation_only"] is True

    # -- Edge cases ---------------------------------------------------------

    def test_multiple_prepare_calls(self, coordinator):
        s1 = coordinator.prepare_fallback_demos()
        s2 = coordinator.prepare_fallback_demos()
        # Should work without error and replace scenarios
        assert len(s2) >= 1

    def test_validate_without_prepare(self, coordinator):
        """validate_demo_readiness should work even without calling prepare first."""
        status = coordinator.validate_demo_readiness()
        assert isinstance(status, DemoStatus)
