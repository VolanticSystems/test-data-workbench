"""Tests for core.defensive_manager."""

import pytest
from unittest.mock import MagicMock

from test_data_workbench.core.defensive_manager import (
    DefensiveGeneratorManager, GeneratorResult, GeneratorInfo,
)
from test_data_workbench.core.feature_flags import FeatureFlags
from test_data_workbench.core.models import EntityType


# ---------------------------------------------------------------------------
# Helpers — tiny generator stubs
# ---------------------------------------------------------------------------

class GoodGenerator:
    def __init__(self, ref_data=None):
        pass

    def generate(self, count):
        return [{"id": i, "value": f"good_{i}"} for i in range(count)]


class GoodGeneratorWithRefData:
    def __init__(self, ref_data=None):
        self.ref_data = ref_data

    def generate(self, count):
        return [{"id": i, "ref": str(self.ref_data)} for i in range(count)]


class BadGenerator:
    """Always raises."""
    def __init__(self, ref_data=None):
        pass

    def generate(self, count):
        raise RuntimeError("primary exploded")


class BadFallbackGenerator:
    def generate(self, count):
        raise RuntimeError("fallback exploded")


class FallbackGenerator:
    def generate(self, count):
        return [{"id": i, "source": "fallback"} for i in range(count)]


class EmptyGenerator:
    """Returns empty list."""
    def __init__(self, ref_data=None):
        pass

    def generate(self, count):
        return []


class NoGenerateMethodGenerator:
    """Missing the generate method."""
    def __init__(self, ref_data=None):
        pass


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDefensiveGeneratorManager:

    # -- Registration -------------------------------------------------------

    def test_register_generator(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        assert "users" in defensive_manager.generators

    def test_register_with_dependencies(self, defensive_manager):
        defensive_manager.register_generator(
            "orders", GoodGenerator, dependencies=["users"]
        )
        info = defensive_manager.generators["orders"]
        assert info.dependencies == ["users"]

    # -- generate_safely: unknown entity ------------------------------------

    def test_generate_unknown_entity(self, defensive_manager):
        result = defensive_manager.generate_safely("nonexistent", 5)
        assert result.success is True
        assert len(result.data) == 5
        assert result.generator_used == "unknown_fallback"

    # -- generate_safely: primary succeeds ----------------------------------

    def test_primary_generator_succeeds(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        result = defensive_manager.generate_safely("users", 3)
        assert result.success is True
        assert len(result.data) == 3
        assert result.generator_used == "primary"

    # -- generate_safely: primary fails, fallback succeeds ------------------

    def test_fallback_on_primary_failure(self, defensive_manager):
        defensive_manager.register_generator(
            "users", BadGenerator, fallback_class=FallbackGenerator
        )
        result = defensive_manager.generate_safely("users", 4)
        assert result.success is True
        assert len(result.data) == 4
        assert result.generator_used == "fallback"

    # -- generate_safely: primary + fallback fail → simple fallback ---------

    def test_simple_fallback_on_all_failures(self, defensive_manager):
        defensive_manager.register_generator(
            "users", BadGenerator,
            fallback_class=BadFallbackGenerator,
            entity_type=EntityType.USER,
        )
        result = defensive_manager.generate_safely("users", 2)
        assert result.success is True
        assert len(result.data) == 2
        assert result.generator_used == "simple"

    # -- generate_safely: primary returns empty → fallback ------------------

    def test_empty_result_triggers_fallback(self, defensive_manager):
        defensive_manager.register_generator(
            "users", EmptyGenerator, fallback_class=FallbackGenerator
        )
        result = defensive_manager.generate_safely("users", 3)
        assert result.success is True
        assert result.generator_used == "fallback"

    # -- generate_safely: missing generate method → fallback ----------------

    def test_missing_generate_method_triggers_fallback(self, defensive_manager):
        defensive_manager.register_generator(
            "users", NoGenerateMethodGenerator, fallback_class=FallbackGenerator
        )
        result = defensive_manager.generate_safely("users", 2)
        assert result.success is True
        assert result.generator_used == "fallback"

    # -- generate_with_dependencies -----------------------------------------

    def test_generate_with_dependencies(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        defensive_manager.register_generator(
            "orders", GoodGenerator, dependencies=["users"]
        )
        result = defensive_manager.generate_with_dependencies("orders", 4)
        assert result.success is True
        assert len(result.data) == 4
        # Users should have been generated as dependency
        assert "users" in defensive_manager.reference_data

    def test_generate_with_missing_dependency(self, defensive_manager):
        """Dependency entity not registered — should still succeed via unknown fallback."""
        defensive_manager.register_generator(
            "orders", GoodGenerator, dependencies=["users"]
        )
        result = defensive_manager.generate_with_dependencies("orders", 3)
        assert result.success is True

    # -- batch_generate -----------------------------------------------------

    def test_batch_generate(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        defensive_manager.register_generator(
            "orders", GoodGenerator, dependencies=["users"]
        )
        results = defensive_manager.batch_generate({"users": 5, "orders": 3})
        assert len(results) == 2
        assert results["users"].success is True
        assert results["orders"].success is True

    def test_batch_generate_empty(self, defensive_manager):
        results = defensive_manager.batch_generate({})
        assert results == {}

    # -- Dependency sort with cycles ----------------------------------------

    def test_dependency_cycle_does_not_crash(self, defensive_manager):
        defensive_manager.register_generator("a", GoodGenerator, dependencies=["b"])
        defensive_manager.register_generator("b", GoodGenerator, dependencies=["a"])
        # Should not infinite-loop
        results = defensive_manager.batch_generate({"a": 2, "b": 2})
        assert len(results) == 2

    # -- Error tracking -----------------------------------------------------

    def test_error_counts_tracked(self, defensive_manager):
        defensive_manager.register_generator("x", BadGenerator, fallback_class=FallbackGenerator)
        defensive_manager.generate_safely("x", 1)
        assert "x_primary" in defensive_manager.error_counts

    # -- Performance stats --------------------------------------------------

    def test_performance_stats_tracked(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        defensive_manager.generate_safely("users", 1)
        assert len(defensive_manager.performance_stats) > 0

    def test_performance_stats_trimmed(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        # Simulate >100 entries
        key = "users_primary"
        defensive_manager.performance_stats[key] = list(range(110))
        defensive_manager._record_performance("users", "primary", 0.0)
        assert len(defensive_manager.performance_stats[key]) <= 51

    # -- Health report ------------------------------------------------------

    def test_health_report(self, defensive_manager):
        defensive_manager.register_generator("users", GoodGenerator)
        defensive_manager.generate_safely("users", 1)
        report = defensive_manager.get_health_report()
        assert "registered_generators" in report
        assert report["registered_generators"] == 1

    # -- Feature flag gating ------------------------------------------------

    def test_basic_generation_disabled_skips_primary(self):
        flags = FeatureFlags()
        flags.disable_feature("basic_generation")
        mgr = DefensiveGeneratorManager(flags)
        mgr.register_generator("users", GoodGenerator, fallback_class=FallbackGenerator)
        result = mgr.generate_safely("users", 1)
        # Primary should be skipped → fallback used
        assert result.generator_used in ("fallback", "simple")

    def test_simple_fallbacks_disabled_skips_fallback(self):
        flags = FeatureFlags()
        flags.disable_feature("simple_fallbacks")
        mgr = DefensiveGeneratorManager(flags)
        mgr.register_generator("users", BadGenerator, fallback_class=FallbackGenerator)
        result = mgr.generate_safely("users", 1)
        # Fallback flag check skipped → should go to simple fallback
        # (simple fallback is the last resort, always runs)
        assert result.success is True

    # -- Simple fallback generators -----------------------------------------

    def test_simple_fallback_user(self, defensive_manager):
        defensive_manager.register_generator(
            "users", BadGenerator, entity_type=EntityType.USER
        )
        result = defensive_manager.generate_safely("users", 2)
        assert result.success
        assert all("email" in r for r in result.data)

    def test_simple_fallback_product(self, defensive_manager):
        defensive_manager.register_generator(
            "products", BadGenerator, entity_type=EntityType.PRODUCT
        )
        result = defensive_manager.generate_safely("products", 2)
        assert result.success
        assert all("price" in r for r in result.data)

    def test_simple_fallback_order(self, defensive_manager):
        defensive_manager.register_generator(
            "orders", BadGenerator, entity_type=EntityType.ORDER
        )
        result = defensive_manager.generate_safely("orders", 2)
        assert result.success
        assert all("status" in r for r in result.data)

    def test_simple_fallback_unknown_type(self, defensive_manager):
        defensive_manager.register_generator(
            "widgets", BadGenerator, entity_type=EntityType.UNKNOWN
        )
        result = defensive_manager.generate_safely("widgets", 2)
        assert result.success

    # -- Minimal fallback (simple fallback itself raises) -------------------

    def test_minimal_fallback_when_simple_raises(self, defensive_manager):
        """If even the simple_fallback callable raises, we get minimal data."""
        def exploding_fallback(count):
            raise Exception("boom")

        defensive_manager.register_generator("x", BadGenerator)
        # Monkey-patch the simple_fallback to raise
        defensive_manager.generators["x"].simple_fallback = exploding_fallback
        result = defensive_manager.generate_safely("x", 3)
        assert result.success is True
        assert result.generator_used == "minimal"
        assert len(result.data) == 3

    # -- _load_basic_generators ---------------------------------------------

    def test_basic_generators_loaded(self, defensive_manager):
        assert "user" in defensive_manager.simple_fallbacks
        assert "product" in defensive_manager.simple_fallbacks
        assert "order" in defensive_manager.simple_fallbacks

    def test_basic_generators_produce_correct_counts(self, defensive_manager):
        for name, gen in defensive_manager.simple_fallbacks.items():
            data = gen(5)
            assert len(data) == 5

    # -- Zero count ---------------------------------------------------------

    def test_generate_zero_count(self, defensive_manager):
        result = defensive_manager.generate_safely("whatever", 0)
        assert result.success is True
        assert len(result.data) == 0
