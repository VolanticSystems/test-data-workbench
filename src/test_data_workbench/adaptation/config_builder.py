"""Generate team-friendly configuration files from schema analysis."""

import yaml
from typing import Dict, List, Any
from faker.providers import BaseProvider

from test_data_workbench.core.models import SchemaInfo, EntityType, ScenarioConfig, Table


class ConfigurationBuilder:
    """Generate team-friendly configuration files from schema analysis."""
    
    def __init__(self):
        self.scenario_templates = {
            'small_store': {
                'description': 'Small e-commerce store with basic data',
                'entities': {'customers': 50, 'products': 200, 'orders': 150}
            },
            'growing_business': {
                'description': 'Growing business with moderate traffic',
                'entities': {'customers': 500, 'products': 1000, 'orders': 2000}
            },
            'enterprise': {
                'description': 'Enterprise-scale e-commerce platform',
                'entities': {'customers': 10000, 'products': 5000, 'orders': 50000}
            },
            'testing': {
                'description': 'Minimal data for testing and development',
                'entities': {'customers': 10, 'products': 25, 'orders': 30}
            }
        }
    
    def create_scenario_templates(self, schema: SchemaInfo) -> Dict[str, ScenarioConfig]:
        """Build YAML scenario files for common business situations."""
        scenarios = {}
        
        for scenario_name, template in self.scenario_templates.items():
            # Adapt template to discovered schema
            adapted_entities = {}
            
            for table in schema.tables:
                entity_key = self._table_to_entity_key(table)
                if entity_key in template['entities']:
                    adapted_entities[table.name] = template['entities'][entity_key]
                elif table.entity_type != EntityType.UNKNOWN:
                    # Add reasonable default for discovered entities
                    adapted_entities[table.name] = self._get_default_count(
                        table.entity_type, scenario_name
                    )
            
            scenarios[scenario_name] = ScenarioConfig(
                name=scenario_name,
                description=template['description'],
                entities=adapted_entities,
                relationships=self._extract_relationships(schema),
                constraints=self._build_constraints(schema, adapted_entities)
            )
        
        return scenarios
    
    def generate_faker_providers(self, entity_types: Dict[str, EntityType]) -> List[BaseProvider]:
        """Create custom Faker providers matching schema patterns."""
        providers = []
        
        # E-commerce specific provider
        class EcommerceProvider(BaseProvider):
            """Custom provider for e-commerce data."""
            
            def product_category(self):
                categories = [
                    'Electronics', 'Clothing', 'Home & Garden', 'Sports',
                    'Books', 'Beauty', 'Automotive', 'Toys', 'Jewelry'
                ]
                return self.random_element(categories)
            
            def order_status(self):
                statuses = ['pending', 'processing', 'shipped', 'delivered', 'cancelled']
                weights = [10, 20, 30, 35, 5]  # Weighted distribution
                return self.random_choices(statuses, weights)[0]
            
            def product_sku(self):
                return f"{self.random_uppercase_letter()}{self.random_uppercase_letter()}-{self.random_int(1000, 9999)}"
            
            def price(self, min_price=5.0, max_price=500.0):
                return round(self.random.uniform(min_price, max_price), 2)
            
            def customer_tier(self):
                return self.random_element(['bronze', 'silver', 'gold', 'platinum'])
        
        providers.append(EcommerceProvider)
        
        return providers
    
    def create_team_config_file(self, schema: SchemaInfo, scenarios: Dict[str, ScenarioConfig]) -> str:
        """Create main team configuration YAML file."""
        config = {
            'version': '4.0',
            'project': {
                'name': f"{schema.database_name}_test_data",
                'description': f"Generated test data for {schema.database_name}",
                'schema_info': {
                    'total_tables': len(schema.tables),
                    'entity_types': sorted(set(t.entity_type.value for t in schema.tables)),
                    'has_relationships': len(schema.relationships) > 0
                }
            },
            'scenarios': {},
            'generators': {},
            'team': {
                'safe_mode': True,
                'fallback_enabled': True,
                'validation_required': True
            }
        }
        
        # Add scenario configs
        for name, scenario in scenarios.items():
            config['scenarios'][name] = {
                'description': scenario.description,
                'entities': scenario.entities,
                'relationships': scenario.relationships,
                'constraints': scenario.constraints
            }
        
        # Add generator configs
        for table in schema.tables:
            config['generators'][table.name] = {
                'entity_type': table.entity_type.value,
                'table_name': table.name,
                'columns': [
                    {
                        'name': col.name,
                        'type': col.data_type,
                        'nullable': col.nullable,
                        'primary_key': col.is_primary_key,
                        'foreign_key': col.is_foreign_key
                    }
                    for col in table.columns
                ],
                'relationships': [
                    {
                        'to_table': rel.to_table,
                        'from_column': rel.from_column,
                        'to_column': rel.to_column,
                        'type': rel.relationship_type
                    }
                    for rel in schema.relationships if rel.from_table == table.name
                ]
            }
        
        return yaml.dump(config, default_flow_style=False, sort_keys=False)
    
    def create_contribution_guide(self, schema: SchemaInfo) -> str:
        """Create YAML guide for team contributions."""
        guide = {
            'contribution_guide': {
                'overview': 'How to safely contribute to this project',
                'skill_levels': {
                    'beginner': {
                        'description': 'New to Python/data generation',
                        'tasks': [
                            'Edit scenario counts in scenarios/*.yaml',
                            'Modify basic generator templates',
                            'Add custom Faker providers'
                        ],
                        'safe_files': [
                            'scenarios/custom_*.yaml',
                            'generators/templates/basic_*.py'
                        ]
                    },
                    'intermediate': {
                        'description': 'Comfortable with Python',
                        'tasks': [
                            'Create new entity generators',
                            'Add business rule validation',
                            'Implement relationship handling'
                        ],
                        'safe_files': [
                            'generators/custom/*.py',
                            'core/validators/*.py'
                        ]
                    },
                    'advanced': {
                        'description': 'Experienced with databases/schemas',
                        'tasks': [
                            'Enhance schema analysis',
                            'Optimize performance',
                            'Add new entity type detection'
                        ],
                        'safe_files': [
                            'adaptation/*.py',
                            'tools/*.py'
                        ]
                    }
                },
                'entities_available': [
                    {
                        'table': table.name,
                        'entity_type': table.entity_type.value,
                        'difficulty': self._assess_difficulty(table),
                        'dependencies': self._get_dependencies(table, schema)
                    }
                    for table in schema.tables
                ]
            }
        }
        
        return yaml.dump(guide, default_flow_style=False, sort_keys=False)
    
    def _table_to_entity_key(self, table: Table) -> str:
        """Map table to entity key for scenario templates."""
        mapping = {
            EntityType.USER: 'customers',
            EntityType.CUSTOMER: 'customers', 
            EntityType.PRODUCT: 'products',
            EntityType.ORDER: 'orders',
            EntityType.REVIEW: 'reviews'
        }
        return mapping.get(table.entity_type, table.name)
    
    def _get_default_count(self, entity_type: EntityType, scenario: str) -> int:
        """Get reasonable default count for entity type and scenario."""
        base_counts = {
            EntityType.USER: {'testing': 5, 'small_store': 25, 'growing_business': 250, 'enterprise': 2500},
            EntityType.CUSTOMER: {'testing': 5, 'small_store': 25, 'growing_business': 250, 'enterprise': 2500},
            EntityType.PRODUCT: {'testing': 10, 'small_store': 50, 'growing_business': 500, 'enterprise': 2000},
            EntityType.ORDER: {'testing': 8, 'small_store': 75, 'growing_business': 800, 'enterprise': 10000},
            EntityType.REVIEW: {'testing': 15, 'small_store': 100, 'growing_business': 1200, 'enterprise': 20000},
            EntityType.CATEGORY: {'testing': 3, 'small_store': 8, 'growing_business': 15, 'enterprise': 25}
        }
        
        return base_counts.get(entity_type, {'testing': 5, 'small_store': 20, 'growing_business': 100, 'enterprise': 500})[scenario]
    
    def _extract_relationships(self, schema: SchemaInfo) -> List[str]:
        """Extract relationship descriptions for config."""
        return [
            f"{rel.from_table}.{rel.from_column} -> {rel.to_table}.{rel.to_column}"
            for rel in schema.relationships
        ]
    
    def _build_constraints(self, schema: SchemaInfo, entities: Dict[str, int]) -> Dict[str, Any]:
        """Build constraint configuration from schema analysis."""
        constraints = {
            'referential_integrity': True,
            'unique_constraints': True,
            'business_rules': []
        }
        
        # Add business rules from schema analysis
        for rule in schema.business_rules:
            constraints['business_rules'].append({
                'description': rule.description,
                'type': rule.rule_type,
                'confidence': rule.confidence,
                'affected_columns': rule.affected_columns
            })
        
        return constraints
    
    def _assess_difficulty(self, table: Table) -> str:
        """Assess difficulty level for contributing to this table."""
        if table.entity_type == EntityType.UNKNOWN:
            return 'advanced'
        elif len(table.relationships) > 3:
            return 'intermediate'
        elif table.entity_type in [EntityType.USER, EntityType.PRODUCT]:
            return 'beginner'
        else:
            return 'intermediate'
    
    def _get_dependencies(self, table: Table, schema: SchemaInfo) -> List[str]:
        """Get list of tables this table depends on."""
        return [
            rel.to_table for rel in schema.relationships 
            if rel.from_table == table.name
        ]
    
    def create_env_template(self) -> str:
        """Create environment configuration template."""
        template = {
            'environment': {
                'database': {
                    'host': '${DB_HOST:localhost}',
                    'port': '${DB_PORT:5432}',
                    'database': '${DB_NAME:testdb}',
                    'username': '${DB_USER:postgres}',
                    'password': '${DB_PASS:password}'
                },
                'generation': {
                    'batch_size': '${BATCH_SIZE:1000}',
                    'parallel_workers': '${WORKERS:4}',
                    'safe_mode': '${SAFE_MODE:true}',
                    'fallback_enabled': '${FALLBACK_ENABLED:true}'
                },
                'team': {
                    'validation_level': '${VALIDATION_LEVEL:strict}',
                    'experimental_features': '${EXPERIMENTAL:false}',
                    'auto_backup': '${AUTO_BACKUP:true}'
                }
            }
        }
        
        return yaml.dump(template, default_flow_style=False)