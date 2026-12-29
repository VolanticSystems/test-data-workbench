"""End-to-end workflow: analyze a schema, then write generators for it."""

import asyncio
import time
from pathlib import Path
from typing import Dict, List, Optional
import logging

from .schema_analyzer import SchemaAnalyzer
from .generator_factory import GeneratorFactory
from .config_builder import ConfigurationBuilder
from .constraint_check import check_constraints, generate_sample_dataset
from test_data_workbench.core.models import AdaptationResult, SchemaInfo
from test_data_workbench.core.template_generator import TeamTemplateGenerator


class RapidAdapter:
    """End-to-end workflow: analyze a schema, then write generators for it."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.start_time = 0
        self.phase_times = {}
        
    async def analyze_and_adapt(self, production_connection: str,
                               output_dir: str = "generated",
                               metadata_only: bool = False) -> AdaptationResult:
        """
        Complete analysis and generator creation workflow.

        Target times (reported, not enforced):
        - Schema discovery: 30 seconds
        - Generator creation: 30 seconds
        - Template generation: 30 seconds

        metadata_only=True passes through to schema discovery: structure
        is reflected via the SQLAlchemy inspector only, with zero SQL
        issued against table row data.
        """
        self.start_time = time.time()
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)

        try:
            # Phase 1: Schema Discovery (30 seconds)
            schema_info = await self._phase_1_schema_discovery(production_connection, metadata_only)
            
            # Phase 2: Generator Creation (30 seconds)
            generated_code = await self._phase_2_generator_creation(schema_info)

            # Post-generation constraint check: best-effort, never blocks
            # or fails the deploy - see _run_constraint_check().
            constraint_check_summary = self._run_constraint_check(schema_info, generated_code)

            # Phase 3: Template Generation (30 seconds)
            config_files, templates = await self._phase_3_template_generation(schema_info, output_path)

            # Write all files
            await self._write_output_files(output_path, generated_code, config_files, templates)

            total_time = time.time() - self.start_time

            self.logger.info(f"✅ Rapid adaptation completed in {total_time:.1f} seconds")
            self._log_phase_times()

            return AdaptationResult(
                schema_info=schema_info,
                generated_code=generated_code,
                config_files=config_files,
                templates=templates,
                analysis_time=total_time,
                success=True,
                errors=[],
                constraint_check_summary=constraint_check_summary
            )
            
        except Exception as e:
            total_time = time.time() - self.start_time
            error_msg = f"Rapid adaptation failed after {total_time:.1f}s: {str(e)}"
            self.logger.error(error_msg)
            
            # Return fallback result
            return await self._create_fallback_result(output_path, error_msg)
    
    async def _phase_1_schema_discovery(self, connection_string: str,
                                         metadata_only: bool = False) -> SchemaInfo:
        """Phase 1: Rapid schema analysis - target 30 seconds."""
        phase_start = time.time()
        self.logger.info("🔍 Phase 1: Schema Discovery (30s target)")

        try:
            analyzer = SchemaAnalyzer()
            schema_info = await analyzer.analyze_production_schema(connection_string, metadata_only=metadata_only)
            
            if not schema_info.tables:
                # Quick fallback schema for demo purposes
                schema_info = self._create_demo_schema()
            
            phase_time = time.time() - phase_start
            self.phase_times['schema_discovery'] = phase_time
            
            self.logger.info(f"✅ Schema discovery: {len(schema_info.tables)} tables, "
                           f"{len(schema_info.relationships)} relationships ({phase_time:.1f}s)")
            
            return schema_info
            
        except Exception as e:
            self.logger.warning(f"Schema analysis failed, using fallback: {e}")
            return self._create_demo_schema()
    
    async def _phase_2_generator_creation(self, schema_info: SchemaInfo) -> Dict[str, str]:
        """Phase 2: Auto-generate Python classes - target 30 seconds."""
        phase_start = time.time()
        self.logger.info("🏭 Phase 2: Generator Creation (30s target)")
        
        try:
            factory = GeneratorFactory()
            generator_set = factory.create_generators_from_schema(schema_info)
            
            # Add fallback generators for safety
            for table_name in schema_info.table_names:
                if table_name not in generator_set.generators:
                    generator_set.generators[table_name] = generator_set.fallback_generators.get(
                        table_name, self._create_emergency_generator(table_name)
                    )
            
            phase_time = time.time() - phase_start
            self.phase_times['generator_creation'] = phase_time
            
            self.logger.info(f"✅ Generated {len(generator_set.generators)} generators ({phase_time:.1f}s)")
            
            return generator_set.generators
            
        except Exception as e:
            self.logger.warning(f"Generator creation failed, using emergency fallbacks: {e}")
            return {
                table.name: self._create_emergency_generator(table.name)
                for table in schema_info.tables[:10]  # Limit for speed
            }

    def _run_constraint_check(self, schema_info: SchemaInfo,
                               generated_code: Dict[str, str]) -> Optional[str]:
        """Best-effort post-generation constraint check.

        Generates a small in-memory sample from the freshly-created
        generator code and reports whether it satisfies the schema's
        discoverable constraints (primary key uniqueness, not-null,
        foreign-key range) - see adaptation.constraint_check. Never
        raises: any failure here is logged and swallowed so a problem in
        this diagnostic can't take down the deploy itself.
        """
        try:
            if not schema_info.tables or not generated_code:
                return None
            dataset = generate_sample_dataset(schema_info, generated_code)
            if not dataset:
                return None
            result = check_constraints(schema_info, dataset)
            return result.summary_line()
        except Exception as e:
            self.logger.warning(f"Constraint check skipped: {e}")
            return None
    
    async def _phase_3_template_generation(self, schema_info: SchemaInfo, 
                                         output_path: Path) -> tuple[Dict[str, str], Dict[str, str]]:
        """Phase 3: Create team templates and configs - target 30 seconds."""
        phase_start = time.time()
        self.logger.info("📝 Phase 3: Template Generation (30s target)")
        
        try:
            config_builder = ConfigurationBuilder()
            template_generator = TeamTemplateGenerator()
            
            # Generate configurations in parallel
            config_tasks = [
                self._generate_main_config(config_builder, schema_info),
                self._generate_scenario_configs(config_builder, schema_info),
                self._generate_team_guide(template_generator, schema_info)
            ]
            
            config_results = await asyncio.gather(*config_tasks)
            config_files = {}
            for configs in config_results:
                config_files.update(configs)
            
            # Generate team templates
            templates = await self._generate_team_templates(template_generator, schema_info)
            
            phase_time = time.time() - phase_start
            self.phase_times['template_generation'] = phase_time
            
            self.logger.info(f"✅ Generated {len(config_files)} configs, "
                           f"{len(templates)} templates ({phase_time:.1f}s)")
            
            return config_files, templates
            
        except Exception as e:
            self.logger.warning(f"Template generation failed, using minimal configs: {e}")
            return await self._create_minimal_configs(schema_info)
    
    async def _generate_main_config(self, config_builder: ConfigurationBuilder, 
                                   schema_info: SchemaInfo) -> Dict[str, str]:
        """Generate main configuration files."""
        scenarios = config_builder.create_scenario_templates(schema_info)
        
        return {
            'config.yaml': config_builder.create_team_config_file(schema_info, scenarios),
            '.env.template': config_builder.create_env_template(),
            'contribution_guide.yaml': config_builder.create_contribution_guide(schema_info)
        }
    
    async def _generate_scenario_configs(self, config_builder: ConfigurationBuilder, 
                                        schema_info: SchemaInfo) -> Dict[str, str]:
        """Generate business scenario configurations."""
        scenarios = config_builder.create_scenario_templates(schema_info)
        
        scenario_files = {}
        for name, scenario in scenarios.items():
            scenario_yaml = f"""
name: {scenario.name}
description: {scenario.description}

entities:
{chr(10).join(f'  {entity}: {count}' for entity, count in scenario.entities.items())}

relationships: {scenario.relationships}

constraints:
  referential_integrity: true
  validate_schema: true
"""
            scenario_files[f'scenarios/{name}.yaml'] = scenario_yaml
        
        return scenario_files
    
    async def _generate_team_guide(self, template_generator: TeamTemplateGenerator, 
                                  schema_info: SchemaInfo) -> Dict[str, str]:
        """Generate team contribution guide."""
        return {
            'README.md': template_generator.create_readme_template(schema_info),
            'CONTRIBUTING.md': template_generator.create_contribution_template('generator', 'beginner')
        }
    
    async def _generate_team_templates(self, template_generator: TeamTemplateGenerator, 
                                      schema_info: SchemaInfo) -> Dict[str, str]:
        """Generate safe contribution templates for team."""
        templates = {}
        
        # Create templates for top entity types found
        common_entities = ['user', 'customer', 'product', 'order', 'review']
        
        for entity_type in common_entities:
            # Find matching table
            matching_table = None
            for table in schema_info.tables:
                if entity_type in table.name.lower():
                    matching_table = table
                    break
            
            # Generate templates for all skill levels
            for skill_level in ['beginner', 'intermediate', 'advanced']:
                template_content = template_generator.create_generator_template(
                    entity_type, matching_table, skill_level
                )
                templates[f'generators/templates/{entity_type}_{skill_level}.py'] = template_content
        
        # Business scenario templates
        for scenario in ['small_demo', 'load_test', 'presentation']:
            scenario_template = template_generator.create_scenario_template(
                scenario.replace('_', ' ').title()
            )
            templates[f'scenarios/templates/{scenario}_template.yaml'] = scenario_template
        
        return templates
    
    async def _write_output_files(self, output_path: Path, 
                                 generated_code: Dict[str, str],
                                 config_files: Dict[str, str], 
                                 templates: Dict[str, str]) -> None:
        """Write all generated files to output directory."""
        all_files = {
            **{f'generators/{name}.py': code for name, code in generated_code.items()},
            **config_files,
            **templates
        }
        
        write_tasks = []
        for relative_path, content in all_files.items():
            full_path = output_path / relative_path
            write_tasks.append(self._write_file_async(full_path, content))
        
        await asyncio.gather(*write_tasks, return_exceptions=True)
    
    async def _write_file_async(self, file_path: Path, content: str) -> None:
        """Asynchronously write file with directory creation."""
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Use aiofiles for true async I/O if available, otherwise fallback
            try:
                import aiofiles
                async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
                    await f.write(content)
            except ImportError:
                # Fallback to sync I/O
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                    
        except Exception as e:
            self.logger.error(f"Failed to write {file_path}: {e}")
    
    def _create_demo_schema(self) -> SchemaInfo:
        """Create demo schema for fallback/demo purposes."""
        from test_data_workbench.core.models import Table, Column, EntityType, ConstraintType
        
        # Create sample tables for e-commerce demo
        tables = []
        
        # Users table
        user_columns = [
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("username", "varchar(50)", False),
            Column("email", "varchar(100)", False),
            Column("first_name", "varchar(50)", True),
            Column("last_name", "varchar(50)", True),
            Column("created_at", "timestamp", False)
        ]
        tables.append(Table("users", user_columns, 1000, EntityType.USER))
        
        # Products table
        product_columns = [
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("name", "varchar(200)", False),
            Column("description", "text", True),
            Column("price", "decimal(10,2)", False),
            Column("category_id", "integer", True, constraints=[ConstraintType.FOREIGN_KEY]),
            Column("created_at", "timestamp", False)
        ]
        tables.append(Table("products", product_columns, 5000, EntityType.PRODUCT))
        
        # Orders table
        order_columns = [
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("user_id", "integer", False, constraints=[ConstraintType.FOREIGN_KEY]),
            Column("total", "decimal(10,2)", False),
            Column("status", "varchar(20)", False),
            Column("created_at", "timestamp", False)
        ]
        tables.append(Table("orders", order_columns, 15000, EntityType.ORDER))
        
        return SchemaInfo(
            database_name="demo_ecommerce",
            tables=tables,
            relationships=[],
            business_rules=[],
            analysis_metadata={'fallback_mode': True, 'demo_data': True}
        )
    
    def _create_emergency_generator(self, table_name: str) -> str:
        """Create emergency fallback generator."""
        return f'''
from faker import Faker
from typing import Optional
import random

class {table_name.title().replace('_', '')}Generator:
    """Emergency fallback generator for {table_name}."""

    def __init__(self, seed: Optional[int] = None):
        self.fake = Faker()
        if seed is not None:
            Faker.seed(seed)
            random.seed(seed)

    def generate(self, count: int = 1):
        return [
            {{
                "id": i + 1,
                "name": f"{table_name}_{{i}}",
                "data": self.fake.text(max_nb_chars=100),
                "emergency_generated": True
            }}
            for i in range(count)
        ]

# Emergency usage
if __name__ == "__main__":
    gen = {table_name.title().replace('_', '')}Generator()
    print(gen.generate(5))
'''
    
    async def _create_fallback_result(self, output_path: Path, error_msg: str) -> AdaptationResult:
        """Create minimal fallback result when everything fails."""
        self.logger.info("🆘 Creating emergency fallback result")
        
        schema_info = self._create_demo_schema()
        
        # Create minimal working generators
        emergency_generators = {
            'users': self._create_emergency_generator('users'),
            'products': self._create_emergency_generator('products'),
            'orders': self._create_emergency_generator('orders')
        }
        
        # Minimal config
        minimal_config = {
            'emergency_config.yaml': '''
version: "4.0"
mode: "emergency_fallback"
reason: "Rapid adaptation failed - using emergency generators"

entities:
  users: 50
  products: 100  
  orders: 75

safety:
  fallback_only: true
  validate_output: false
'''
        }
        
        # Write emergency files
        await self._write_output_files(output_path, emergency_generators, minimal_config, {})
        
        return AdaptationResult(
            schema_info=schema_info,
            generated_code=emergency_generators,
            config_files=minimal_config,
            templates={},
            analysis_time=time.time() - self.start_time,
            success=False,
            errors=[error_msg]
        )
    
    async def _create_minimal_configs(self, schema_info: SchemaInfo) -> tuple[Dict[str, str], Dict[str, str]]:
        """Create minimal configs when template generation fails."""
        config_files = {
            'minimal_config.yaml': f'''
version: "4.0"
database: "{schema_info.database_name}"
mode: "minimal_fallback"

entities:
{chr(10).join(f'  {table.name}: 100' for table in schema_info.tables[:5])}

settings:
  fallback_mode: true
  validation: false
'''
        }
        
        templates = {
            'generators/templates/basic_fallback.py': '''
from faker import Faker

class BasicGenerator:
    def __init__(self):
        self.fake = Faker()
    
    def generate(self, count=1):
        return [{"id": i, "data": self.fake.text()} for i in range(count)]
'''
        }
        
        return config_files, templates
    
    def _log_phase_times(self) -> None:
        """Log detailed phase timing information."""
        self.logger.info("📊 Rapid Adaptation Performance:")
        for phase, duration in self.phase_times.items():
            status = "✅" if duration <= 30 else "⚠️"
            self.logger.info(f"  {status} {phase}: {duration:.1f}s")
        
        total_time = sum(self.phase_times.values())
        overall_status = "✅" if total_time <= 90 else "⚠️"
        self.logger.info(f"  {overall_status} Total: {total_time:.1f}s (target: 90s)")


# CLI interface for rapid deployment
async def rapid_deploy_cli(connection_string: str, output_dir: str = "generated") -> bool:
    """Command-line interface for rapid deployment."""
    
    print("Test Data Workbench: deployment")
    print("=" * 50)
    
    adapter = RapidAdapter()
    result = await adapter.analyze_and_adapt(connection_string, output_dir)
    
    if result.success:
        print(f"\n✅ SUCCESS! Generated in {result.analysis_time:.1f} seconds")
        print(f"📁 Output directory: {output_dir}")
        print(f"🏭 Generators: {len(result.generated_code)}")
        print(f"⚙️  Configs: {len(result.config_files)}")
        print(f"📋 Templates: {len(result.templates)}")
        print(f"📊 Tables analyzed: {len(result.schema_info.tables)}")
        
        print("\n🎯 Next steps:")
        print("1. Review generated files")
        print("2. Run: python tools/validate_output.py")
        print("3. Generate test data: python tools/generate_data.py")
        
        return True
    else:
        print(f"\n❌ FAILED after {result.analysis_time:.1f} seconds")
        print("Errors:")
        for error in result.errors:
            print(f"  - {error}")
        
        print("\n🆘 Emergency fallback created - basic functionality available")
        return False


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python rapid_deployment.py <connection_string> [output_dir]")
        print("Example: python rapid_deployment.py 'postgresql://user:pass@host:5432/dbname'")
        sys.exit(1)
    
    connection_string = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "generated"
    
    # Run rapid deployment
    asyncio.run(rapid_deploy_cli(connection_string, output_dir))