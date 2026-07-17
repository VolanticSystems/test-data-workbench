"""Tests for core.feature_flags."""

import pytest
from test_data_workbench.core.feature_flags import FeatureFlags


class TestFeatureFlags:

    def test_default_enabled_features(self, feature_flags):
        assert feature_flags.is_enabled("basic_generation")
        assert feature_flags.is_enabled("schema_analysis")
        assert feature_flags.is_enabled("simple_fallbacks")
        assert feature_flags.is_enabled("validation")
        assert feature_flags.is_enabled("templates")

    def test_experimental_features_not_enabled_by_default(self, feature_flags):
        assert not feature_flags.is_enabled("advanced_relationships")
        assert not feature_flags.is_enabled("ml_pattern_detection")

    def test_enable_experimental(self, feature_flags):
        result = feature_flags.enable_experimental("advanced_relationships")
        assert result is True
        assert feature_flags.is_enabled("advanced_relationships")

    def test_enable_non_experimental_fails(self, feature_flags):
        result = feature_flags.enable_experimental("totally_made_up")
        assert result is False
        assert not feature_flags.is_enabled("totally_made_up")

    def test_disable_feature(self, feature_flags):
        assert feature_flags.is_enabled("basic_generation")
        feature_flags.disable_feature("basic_generation")
        assert not feature_flags.is_enabled("basic_generation")

    def test_disable_removes_from_enabled(self, feature_flags):
        feature_flags.disable_feature("validation")
        assert "validation" not in feature_flags.enabled_features

    def test_get_safe_features(self, feature_flags):
        safe = feature_flags.get_safe_features()
        assert "basic_generation" in safe
        # Disable one and verify
        feature_flags.disable_feature("templates")
        safe = feature_flags.get_safe_features()
        assert "templates" not in safe

    def test_safe_mode(self, safe_mode_flags):
        assert safe_mode_flags.is_enabled("basic_generation")
        assert safe_mode_flags.is_enabled("simple_fallbacks")
        assert safe_mode_flags.is_enabled("validation")
        # Non-safe features should not be enabled
        assert not safe_mode_flags.is_enabled("schema_analysis")
        assert not safe_mode_flags.is_enabled("templates")

    def test_unknown_feature_is_not_enabled(self, feature_flags):
        assert not feature_flags.is_enabled("does_not_exist")

    def test_disable_then_re_enable_experimental(self, feature_flags):
        feature_flags.enable_experimental("advanced_relationships")
        assert feature_flags.is_enabled("advanced_relationships")
        feature_flags.disable_feature("advanced_relationships")
        assert not feature_flags.is_enabled("advanced_relationships")
        # Re-enable
        feature_flags.enable_experimental("advanced_relationships")
        # It was added back to enabled but also in disabled — disable takes precedence
        # Actually disable_feature does discard from enabled_features, so re-enable should work
        assert feature_flags.is_enabled("advanced_relationships")
