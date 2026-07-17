"""Tests for adaptation.config_builder."""

import pytest
import yaml

from test_data_workbench.adaptation.config_builder import ConfigurationBuilder
from test_data_workbench.core.models import SchemaInfo, Table, Column, EntityType, ConstraintType


class TestConfigurationBuilder:

    @pytest.fixture
    def builder(self):
        return ConfigurationBuilder()

    # -- create_scenario_templates ------------------------------------------

    def test_creates_all_scenarios(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        assert "small_store" in scenarios
        assert "growing_business" in scenarios
        assert "enterprise" in scenarios
        assert "testing" in scenarios

    def test_scenario_has_entities(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        for name, scenario in scenarios.items():
            assert len(scenario.entities) > 0
            assert scenario.name == name
            assert scenario.description != ""

    def test_scenario_counts_are_positive(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        for scenario in scenarios.values():
            for entity, count in scenario.entities.items():
                assert count > 0, f"{scenario.name}/{entity} has count {count}"

    def test_testing_scenario_is_small(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        testing = scenarios["testing"]
        for count in testing.entities.values():
            assert count <= 100

    def test_enterprise_scenario_is_large(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        enterprise = scenarios["enterprise"]
        assert any(count >= 1000 for count in enterprise.entities.values())

    # -- create_team_config_file --------------------------------------------

    def test_config_file_is_valid_yaml(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        config_str = builder.create_team_config_file(demo_schema, scenarios)
        parsed = yaml.safe_load(config_str)
        assert isinstance(parsed, dict)

    def test_config_has_required_sections(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        config_str = builder.create_team_config_file(demo_schema, scenarios)
        parsed = yaml.safe_load(config_str)
        assert "version" in parsed
        assert "project" in parsed
        assert "scenarios" in parsed
        assert "generators" in parsed
        assert "team" in parsed

    def test_config_version(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        config_str = builder.create_team_config_file(demo_schema, scenarios)
        parsed = yaml.safe_load(config_str)
        assert parsed["version"] == "4.0"

    def test_config_safe_mode_enabled(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        config_str = builder.create_team_config_file(demo_schema, scenarios)
        parsed = yaml.safe_load(config_str)
        assert parsed["team"]["safe_mode"] is True
        assert parsed["team"]["fallback_enabled"] is True

    def test_config_generator_columns(self, builder, demo_schema):
        scenarios = builder.create_scenario_templates(demo_schema)
        config_str = builder.create_team_config_file(demo_schema, scenarios)
        parsed = yaml.safe_load(config_str)
        users_gen = parsed["generators"]["users"]
        assert len(users_gen["columns"]) > 0
        col_names = [c["name"] for c in users_gen["columns"]]
        assert "id" in col_names

    # -- create_contribution_guide ------------------------------------------

    def test_contribution_guide_is_valid_yaml(self, builder, demo_schema):
        guide_str = builder.create_contribution_guide(demo_schema)
        parsed = yaml.safe_load(guide_str)
        assert isinstance(parsed, dict)
        assert "contribution_guide" in parsed

    def test_contribution_guide_has_skill_levels(self, builder, demo_schema):
        guide_str = builder.create_contribution_guide(demo_schema)
        parsed = yaml.safe_load(guide_str)
        guide = parsed["contribution_guide"]
        assert "beginner" in guide["skill_levels"]
        assert "intermediate" in guide["skill_levels"]
        assert "advanced" in guide["skill_levels"]

    def test_contribution_guide_lists_entities(self, builder, demo_schema):
        guide_str = builder.create_contribution_guide(demo_schema)
        parsed = yaml.safe_load(guide_str)
        entities = parsed["contribution_guide"]["entities_available"]
        assert len(entities) == len(demo_schema.tables)

    # -- create_env_template ------------------------------------------------

    def test_env_template_is_valid_yaml(self, builder):
        env_str = builder.create_env_template()
        parsed = yaml.safe_load(env_str)
        assert "environment" in parsed
        assert "database" in parsed["environment"]
        assert "generation" in parsed["environment"]

    # -- generate_faker_providers -------------------------------------------

    def test_faker_providers_returned(self, builder):
        providers = builder.generate_faker_providers({})
        assert len(providers) >= 1

    # -- _table_to_entity_key -----------------------------------------------

    def test_user_maps_to_customers(self, builder, user_table):
        assert builder._table_to_entity_key(user_table) == "customers"

    def test_product_maps_to_products(self, builder, product_table):
        assert builder._table_to_entity_key(product_table) == "products"

    def test_unknown_maps_to_table_name(self, builder):
        table = Table("widgets", [Column("id", "integer")], entity_type=EntityType.UNKNOWN)
        assert builder._table_to_entity_key(table) == "widgets"

    # -- _assess_difficulty -------------------------------------------------

    def test_user_table_is_beginner(self, builder, user_table):
        assert builder._assess_difficulty(user_table) == "beginner"

    def test_unknown_table_is_advanced(self, builder):
        table = Table("xyz", [Column("id", "integer")], entity_type=EntityType.UNKNOWN)
        assert builder._assess_difficulty(table) == "advanced"

    # -- _get_default_count -------------------------------------------------

    def test_default_count_user_testing(self, builder):
        count = builder._get_default_count(EntityType.USER, "testing")
        assert count == 5

    def test_default_count_product_enterprise(self, builder):
        count = builder._get_default_count(EntityType.PRODUCT, "enterprise")
        assert count == 2000

    def test_default_count_unknown_type(self, builder):
        count = builder._get_default_count(EntityType.ANALYTICS, "testing")
        assert count == 5  # falls through to the default dict

    # -- Empty schema -------------------------------------------------------

    def test_empty_schema(self, builder, empty_schema):
        scenarios = builder.create_scenario_templates(empty_schema)
        # Scenarios created but with no entities
        for scenario in scenarios.values():
            assert len(scenario.entities) == 0

    def test_empty_schema_config(self, builder, empty_schema):
        scenarios = builder.create_scenario_templates(empty_schema)
        config_str = builder.create_team_config_file(empty_schema, scenarios)
        parsed = yaml.safe_load(config_str)
        assert parsed["generators"] == {}
