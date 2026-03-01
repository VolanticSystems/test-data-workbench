"""Comprehensive integration tests for V4 Adaptive Framework."""

import asyncio
import pytest
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

from core.models import SchemaInfo, Table, Column, EntityType
from adaptation.schema_analyzer import SchemaAnalyzer
from adaptation.generator_factory import GeneratorFactory
from adaptation.config_builder import ConfigurationBuilder
from adaptation.rapid_deployment import RapidAdapter
from core.defensive_manager import DefensiveGeneratorManager
from core.template_generator import TeamTemplateGenerator
from core.validators import TeamContributionValidator
from core.demo_coordinator import DemoCoordinator


class TestV4Integration:
    """Test complete V4 system integration."""
    
    @pytest.fixture
    def demo_schema(self):
        """Create demo schema for testing."""
        tables = [
            Table(
                name="users",
                columns=[
                    Column("id", "integer", False),
                    Column("username", "varchar(50)", False),
                    Column("email", "varchar(100)", False)
                ],
                entity_type=EntityType.USER,
                row_count=1000
            ),
            Table(
                name="products", 
                columns=[
                    Column("id", "integer", False),
                    Column("name", "varchar(200)", False),
                    Column("price", "decimal(10,2)", False)
                ],
                entity_type=EntityType.PRODUCT,
                row_count=500
            )
        ]
        
        return SchemaInfo(
            database_name="test_ecommerce",
            tables=tables,
            relationships=[],
            business_rules=[]
        )
    
    def test_schema_analyzer_integration(self):
        """Test schema analyzer with fallback."""
        analyzer = SchemaAnalyzer()
        
        # Test entity type identification
        entity_types = analyzer.identify_entity_types([
            "users", "user_profiles", "products", "product_categories", 
            "orders", "order_items"
        ])
        
        assert entity_types["users"] == EntityType.USER
        assert entity_types["products"] == EntityType.PRODUCT
        assert entity_types["orders"] == EntityType.ORDER
    
    def test_generator_factory_integration(self, demo_schema):
        """Test generator factory creates working generators."""
        factory = GeneratorFactory()
        generator_set = factory.create_generators_from_schema(demo_schema)
        
        # Should create generators for all tables
        assert len(generator_set.generators) >= 2
        assert "users" in generator_set.generators
        assert "products" in generator_set.generators
        
        # Should create fallbacks
        assert len(generator_set.fallback_generators) >= 2
        
        # Generated code should be valid Python
        for entity_name, code in generator_set.generators.items():
            assert "class" in code
            assert "generate" in code
            # Should compile without syntax errors
            compile(code, f"{entity_name}_generator.py", "exec")
    
    def test_defensive_manager_integration(self):
        """Test defensive manager with multiple fallback levels."""
        manager = DefensiveGeneratorManager()
        
        # Test unknown entity fallback
        result = manager.generate_safely("unknown_entity", 5)
        
        assert result.success
        assert len(result.data) == 5
        assert result.generator_used in ["unknown_fallback", "simple"]
        
        # Test with dependencies
        result = manager.generate_with_dependencies("users", 3)
        assert result.success
        assert len(result.data) == 3
    
    def test_template_generator_integration(self, demo_schema):
        """Test template generation for all skill levels."""
        generator = TeamTemplateGenerator()
        
        # Test all skill levels
        for skill_level in ["beginner", "intermediate", "advanced"]:
            template = generator.create_generator_template(
                "user", demo_schema.tables[0], skill_level
            )
            
            assert template
            assert "class" in template
            assert "generate" in template
            
            # Should compile without syntax errors
            compile(template, f"user_{skill_level}_template.py", "exec")
        
        # Test scenario template
        scenario = generator.create_scenario_template("Load Testing")
        assert "name:" in scenario
        assert "entities:" in scenario
    
    def test_config_builder_integration(self, demo_schema):
        """Test configuration builder creates valid configs."""
        builder = ConfigurationBuilder()
        
        # Test scenario templates
        scenarios = builder.create_scenario_templates(demo_schema)
        
        assert len(scenarios) >= 3  # Should have multiple scenarios
        assert "testing" in scenarios
        
        for scenario_name, scenario in scenarios.items():
            assert scenario.name == scenario_name
            assert len(scenario.entities) > 0
        
        # Test team config file
        config_yaml = builder.create_team_config_file(demo_schema, scenarios)
        
        assert "version:" in config_yaml
        assert "project:" in config_yaml
        assert "scenarios:" in config_yaml
        assert "generators:" in config_yaml
    
    @pytest.mark.asyncio
    async def test_rapid_deployment_integration(self):
        """Test rapid deployment workflow."""
        adapter = RapidAdapter()
        
        # Use demo connection (will use fallback schema)
        with tempfile.TemporaryDirectory() as temp_dir:
            result = await adapter.analyze_and_adapt(
                "demo://test_connection",
                temp_dir
            )
            
            # Should complete successfully (with fallback)
            assert result.success
            assert result.analysis_time > 0
            assert len(result.generated_code) > 0
            assert len(result.config_files) > 0
            assert len(result.templates) > 0
            
            # Check that files would be created
            assert "generators" in str(result.generated_code.keys())
    
    def test_validation_integration(self, demo_schema):
        """Test validation system integration."""
        validator = TeamContributionValidator(demo_schema)
        
        # Test valid Python generator code
        valid_code = '''
from faker import Faker

class TestGenerator:
    def __init__(self):
        self.fake = Faker()
    
    def generate(self, count=1):
        return [{"id": i, "name": self.fake.name()} for i in range(count)]
'''
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(valid_code)
            f.flush()
            
            result = validator.validate_full_contribution(Path(f.name))
            
            assert result.valid
            assert len(result.errors) == 0
        
        # Clean up
        Path(f.name).unlink()
    
    def test_demo_coordinator_integration(self):
        """Test demo coordinator prepares fallback scenarios."""
        coordinator = DemoCoordinator()
        
        # Prepare fallback demos
        scenarios = coordinator.prepare_fallback_demos()
        
        assert len(scenarios) >= 3  # Should have multiple scenarios
        
        # Should always have emergency fallback
        emergency_scenario = scenarios[-1]
        assert "emergency" in emergency_scenario.name.lower()
        
        # Check demo readiness
        status = coordinator.validate_demo_readiness()
        
        assert status.confidence_score >= 0  # Should have some confidence
        assert status.fallback_plan is not None  # Should have fallback plan
        
        # Get demo report
        report = coordinator.get_demo_report()
        
        assert "overall_readiness" in report
        assert "feature_status" in report
        assert "recommendations" in report
    
    @pytest.mark.asyncio
    async def test_complete_workflow_integration(self):
        """Test complete end-to-end workflow."""
        
        # Step 1: Schema Analysis (with fallback)
        analyzer = SchemaAnalyzer()
        schema_info = analyzer._create_demo_schema()  # Use demo schema
        
        assert schema_info.database_name == "demo_ecommerce"
        assert len(schema_info.tables) >= 3
        
        # Step 2: Generator Creation
        factory = GeneratorFactory()
        generator_set = factory.create_generators_from_schema(schema_info)
        
        assert len(generator_set.generators) >= 3
        
        # Step 3: Defensive Generation
        manager = DefensiveGeneratorManager()
        
        # Register one of the generated generators (simulated)
        for entity_name in ["users", "products", "orders"]:
            if entity_name in generator_set.generators:
                # Simulate successful generation
                result = manager.generate_safely(entity_name, 10)
                assert result.success
                assert len(result.data) == 10
        
        # Step 4: Configuration Generation
        builder = ConfigurationBuilder()
        scenarios = builder.create_scenario_templates(schema_info)
        
        assert len(scenarios) >= 3
        
        # Step 5: Template Generation
        template_gen = TeamTemplateGenerator()
        templates = await self._generate_team_templates_async(template_gen, schema_info)
        
        assert len(templates) >= 6  # At least 3 entities × 2 skill levels
        
        # Step 6: Validation
        validator = TeamContributionValidator(schema_info)
        
        # Validate one of the generated templates
        for template_name, template_code in templates.items():
            if "beginner" in template_name:
                with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                    f.write(template_code)
                    f.flush()
                    
                    result = validator.validate_full_contribution(Path(f.name))
                    # Should be valid or have only warnings
                    assert result.valid or len(result.errors) == 0
                    
                    Path(f.name).unlink()
                    break
        
        # Step 7: Demo Preparation
        coordinator = DemoCoordinator()
        scenarios = coordinator.prepare_fallback_demos()
        status = coordinator.validate_demo_readiness()
        
        assert len(scenarios) >= 3
        assert status.fallback_plan is not None
    
    async def _generate_team_templates_async(self, template_gen, schema_info):
        """Helper to generate team templates asynchronously."""
        templates = {}
        
        entity_types = ["user", "product", "order"]
        skill_levels = ["beginner", "intermediate"]
        
        for entity_type in entity_types:
            for skill_level in skill_levels:
                template = template_gen.create_generator_template(
                    entity_type, skill_level=skill_level
                )
                templates[f"{entity_type}_{skill_level}"] = template
        
        return templates
    
    def test_error_resilience(self):
        """Test system resilience to errors."""
        
        # Test schema analyzer with invalid connection
        analyzer = SchemaAnalyzer()
        
        # This should not crash, should return fallback schema
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            schema_info = loop.run_until_complete(
                analyzer.analyze_production_schema("invalid://connection")
            )
            
            # Should return fallback schema, not crash
            assert schema_info is not None
            assert "error" in schema_info.analysis_metadata or "fallback" in schema_info.analysis_metadata
        finally:
            loop.close()
        
        # Test defensive manager with broken generator
        manager = DefensiveGeneratorManager()
        
        # This should use fallback, not crash
        result = manager.generate_safely("nonexistent_entity", 5)
        assert result.success
        assert len(result.data) == 5
    
    def test_performance_requirements(self):
        """Test that system meets performance requirements."""
        import time
        
        # Schema analysis should be fast
        start_time = time.time()
        analyzer = SchemaAnalyzer()
        entity_types = analyzer.identify_entity_types([
            "users", "products", "orders", "reviews", "categories"
        ])
        analysis_time = time.time() - start_time
        
        assert analysis_time < 1.0  # Should be sub-second
        assert len(entity_types) == 5
        
        # Generator creation should be fast
        start_time = time.time()
        factory = GeneratorFactory()
        # Test simple generation (not full schema)
        simple_code = factory._create_emergency_generator("test_table")
        creation_time = time.time() - start_time
        
        assert creation_time < 0.5  # Should be very fast
        assert "class" in simple_code
        
        # Defensive generation should be fast
        start_time = time.time()
        manager = DefensiveGeneratorManager()
        result = manager.generate_safely("unknown", 100)
        generation_time = time.time() - start_time
        
        assert generation_time < 2.0  # Should be reasonable for 100 records
        assert result.success
        assert len(result.data) == 100


# Integration test runner
if __name__ == "__main__":
    import subprocess
    import sys
    
    print("🧪 Running V4 Integration Tests")
    print("=" * 50)
    
    # Run pytest with verbose output
    result = subprocess.run([
        sys.executable, "-m", "pytest", __file__, "-v", "--tb=short"
    ], capture_output=True, text=True)
    
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    
    if result.returncode == 0:
        print("\n✅ All integration tests passed!")
        print("🎉 V4 Adaptive Framework is ready for production!")
    else:
        print(f"\n❌ Some tests failed (exit code: {result.returncode})")
        print("🔧 Check test output above for details")
    
    sys.exit(result.returncode)