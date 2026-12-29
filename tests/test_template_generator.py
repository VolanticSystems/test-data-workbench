"""Tests for core.template_generator."""

import pytest

from test_data_workbench.core.template_generator import TeamTemplateGenerator
from test_data_workbench.core.models import Table, Column, EntityType, ConstraintType, SchemaInfo


class TestTeamTemplateGenerator:

    @pytest.fixture
    def gen(self):
        return TeamTemplateGenerator()

    # -- create_generator_template ------------------------------------------

    def test_beginner_template_compiles(self, gen):
        code = gen.create_generator_template("user", skill_level="beginner")
        compile(code, "user_beginner.py", "exec")

    def test_intermediate_template_compiles(self, gen):
        code = gen.create_generator_template("product", skill_level="intermediate")
        compile(code, "product_intermediate.py", "exec")

    def test_advanced_template_compiles(self, gen):
        code = gen.create_generator_template("order", skill_level="advanced")
        compile(code, "order_advanced.py", "exec")

    def test_beginner_template_has_class(self, gen):
        code = gen.create_generator_template("user", skill_level="beginner")
        assert "class" in code
        assert "generate" in code

    def test_template_with_table_columns(self, gen, user_table):
        code = gen.create_generator_template("user", table=user_table, skill_level="beginner")
        assert "email" in code
        assert "username" in code

    def test_template_without_table(self, gen):
        code = gen.create_generator_template("widget", skill_level="beginner")
        assert "class" in code
        # Default columns: id, name, created_at
        assert "id" in code

    def test_all_skill_levels(self, gen, user_table):
        for level in ["beginner", "intermediate", "advanced"]:
            code = gen.create_generator_template("user", user_table, level)
            assert "class" in code
            compile(code, f"user_{level}.py", "exec")

    # -- create_scenario_template -------------------------------------------

    def test_scenario_template_has_name(self, gen):
        template = gen.create_scenario_template("Load Testing")
        assert "name:" in template
        assert "load_testing" in template

    def test_scenario_template_has_entities(self, gen):
        template = gen.create_scenario_template("Demo")
        assert "entities:" in template

    def test_scenario_template_custom_entities(self, gen):
        template = gen.create_scenario_template("Custom", entities=["widgets", "gadgets"])
        assert "widgets" in template
        assert "gadgets" in template

    def test_scenario_template_default_entities(self, gen):
        template = gen.create_scenario_template("Default")
        assert "users" in template
        assert "products" in template
        assert "orders" in template

    # -- create_contribution_template ---------------------------------------

    def test_generator_contribution_template(self, gen):
        result = gen.create_contribution_template("generator", "beginner")
        assert "Contributing a New Generator" in result

    def test_scenario_contribution_template(self, gen):
        result = gen.create_contribution_template("scenario", "intermediate")
        assert "Contributing Business Scenarios" in result

    def test_validator_contribution_template(self, gen):
        result = gen.create_contribution_template("validator", "advanced")
        assert "Contributing Validation Rules" in result

    def test_docs_contribution_template(self, gen):
        result = gen.create_contribution_template("documentation", "beginner")
        assert "Contributing Documentation" in result

    def test_unknown_area_falls_back_to_generic(self, gen):
        result = gen.create_contribution_template("nonexistent_area", "beginner")
        assert "Contributing to Test Data Workbench" in result

    # -- create_readme_template ---------------------------------------------

    def test_readme_template(self, gen, demo_schema):
        readme = gen.create_readme_template(demo_schema)
        assert "Test data generators for" in readme
        assert demo_schema.database_name in readme
        assert "users" in readme

    def test_readme_shows_entity_types(self, gen, demo_schema):
        readme = gen.create_readme_template(demo_schema)
        assert "user" in readme.lower()
        assert "product" in readme.lower()

    def test_readme_shows_row_count_when_known(self, gen):
        schema = SchemaInfo(
            "db",
            [Table("users", [Column("id", "integer")], row_count=42, entity_type=EntityType.USER)],
            [], [],
        )
        readme = gen.create_readme_template(schema)
        assert "42 existing records" in readme

    def test_readme_shows_unknown_not_none_when_row_count_missing(self, gen):
        """Metadata-only deploys report row_count=None. The README used to
        render this as the literal string "None existing records" - it
        must now say "unknown" instead."""
        schema = SchemaInfo(
            "db",
            [Table("users", [Column("id", "integer")], row_count=None, entity_type=EntityType.USER)],
            [], [],
        )
        readme = gen.create_readme_template(schema)
        assert "None existing records" not in readme
        assert "row count unknown" in readme

    # -- Skill levels info --------------------------------------------------

    def test_skill_levels_defined(self, gen):
        assert "beginner" in gen.skill_levels
        assert "intermediate" in gen.skill_levels
        assert "advanced" in gen.skill_levels
        for level in gen.skill_levels.values():
            assert "description" in level
            assert "safe_areas" in level
