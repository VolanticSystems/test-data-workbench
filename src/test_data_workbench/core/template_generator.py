"""Create templates allowing team members to contribute safely."""

from typing import Dict, List, Optional
from jinja2 import Template
from pathlib import Path

from .models import EntityType, Table, Column, SchemaInfo


class TeamTemplateGenerator:
    """Create templates allowing team members to contribute safely."""
    
    def __init__(self):
        self.skill_levels = {
            'beginner': {
                'description': 'New to Python, comfortable with basic concepts',
                'safe_areas': ['scenarios', 'simple_generators', 'configuration']
            },
            'intermediate': {
                'description': 'Comfortable with Python, some database knowledge',
                'safe_areas': ['custom_generators', 'validation', 'relationships']
            },
            'advanced': {
                'description': 'Experienced with Python and databases',
                'safe_areas': ['schema_analysis', 'optimization', 'core_systems']
            }
        }
    
    def create_generator_template(self, entity_type: str, 
                                 table: Optional[Table] = None, 
                                 skill_level: str = 'beginner') -> str:
        """Generate copy-paste Python template for specific entity."""
        if skill_level == 'beginner':
            return self._create_basic_template(entity_type, table)
        elif skill_level == 'intermediate':
            return self._create_relationship_template(entity_type, table)
        else:
            return self._create_advanced_template(entity_type, table)
    
    def create_scenario_template(self, business_case: str, 
                                entities: List[str] = None) -> str:
        """Generate YAML template for business scenario configuration."""
        template = Template('''
# {{ business_case }} Scenario Configuration
# Safe to edit - this file only contains data generation rules

name: "{{ scenario_name }}"
description: "{{ description }}"

# Entity counts - adjust these numbers based on your needs
entities:
{%- for entity in entities %}
  {{ entity }}:
    count: {{ default_counts[entity] }}
    # Optional: Add custom rules for this entity
    # rules:
    #   - name: "custom_rule_name"
    #     description: "What this rule does"
    #     implementation: "basic"  # or "advanced"
{%- endfor %}

# Relationships between entities (auto-detected, safe to modify)
relationships:
  referential_integrity: true  # Ensure foreign keys are valid
  cascade_delete: false       # Don't delete related records
  
# Business rules (optional - add custom validation)
business_rules:
  - name: "data_quality"
    description: "Ensure generated data meets quality standards"
    validations:
      - email_format_valid
      - phone_numbers_realistic
      - dates_in_valid_ranges
  
# Generation settings
settings:
  batch_size: 1000           # Records per batch
  use_transactions: true     # Wrap in database transactions
  validate_before_insert: true
  
# Safety settings (recommended to keep these)
safety:
  fallback_on_error: true    # Use simple generators if custom ones fail
  validate_schema: true      # Check generated data matches database schema
  dry_run_first: true        # Test generation before actual run
''')
        
        entities = entities or ['users', 'products', 'orders']
        default_counts = {
            'users': 100,
            'customers': 100,
            'products': 250,
            'orders': 300,
            'reviews': 150,
            'categories': 20
        }
        
        scenario_name = business_case.lower().replace(' ', '_')
        description = f"Generated data scenario for {business_case.lower()}"
        
        return template.render(
            business_case=business_case,
            scenario_name=scenario_name,
            description=description,
            entities=entities,
            default_counts=default_counts
        )
    
    def create_contribution_template(self, area: str, skill_level: str) -> str:
        """Create template for specific contribution area."""
        templates = {
            'generator': self._create_generator_contribution_template,
            'scenario': self._create_scenario_contribution_template,
            'validator': self._create_validator_contribution_template,
            'documentation': self._create_docs_contribution_template
        }
        
        return templates.get(area, self._create_generic_contribution_template)(skill_level)
    
    def _create_basic_template(self, entity_type: str, table: Optional[Table]) -> str:
        """Create beginner-friendly generator template."""
        template = Template('''
"""
{{ entity_type.title() }} Generator - Beginner Template
This template is safe to modify and follows team conventions.

Instructions:
1. Fill in the generate_{{ entity_type }}() function
2. Use the faker library for realistic data (self.fake.name(), etc.)
3. Return a list of dictionaries
4. Test with: python -m pytest tests/test_{{ entity_type }}.py
"""

from faker import Faker

class {{ class_name }}Generator:
    """Generate {{ entity_type }} data - safe beginner template."""
    
    def __init__(self):
        self.fake = Faker()
        # Add any setup here
    
    def generate(self, count: int = 1) -> list[dict]:
        """
        Generate {{ entity_type }} records.
        
        Args:
            count: Number of records to generate
            
        Returns:
            List of {{ entity_type }} dictionaries
        """
        records = []
        
        for i in range(count):
            # TODO: Replace this with your custom {{ entity_type }} data
            record = {
{%- if columns %}
{%- for column in columns %}
                '{{ column.name }}': self._generate_{{ column.name }}(i),
{%- endfor %}
{%- else %}
                'id': i + 1,
                'name': self.fake.name(),
                'created_at': self.fake.date_time_this_year().isoformat()
{%- endif %}
            }
            records.append(record)
        
        return records
    
{%- if columns %}
{%- for column in columns %}
    
    def _generate_{{ column.name }}(self, index: int):
        """Generate value for {{ column.name }} column."""
        # TODO: Implement custom logic for {{ column.name }}
        # Column type: {{ column.data_type }}
        # Nullable: {{ column.nullable }}
        {% if 'id' in column.name -%}
        return index + 1
        {%- elif 'name' in column.name -%}
        return self.fake.name()
        {%- elif 'email' in column.name -%}
        return self.fake.email()
        {%- elif 'phone' in column.name -%}
        return self.fake.phone_number()
        {%- elif 'date' in column.name or 'time' in column.name -%}
        return self.fake.date_time_this_year().isoformat()
        {%- else -%}
        return self.fake.text(max_nb_chars=50)  # Placeholder
        {%- endif %}
{%- endfor %}
{%- endif %}

# Example usage (safe to run):
if __name__ == "__main__":
    generator = {{ class_name }}Generator()
    sample_data = generator.generate(5)
    print(f"Generated {len(sample_data)} {{ entity_type }} records")
    for record in sample_data:
        print(record)
''')
        
        columns = table.columns if table else []
        class_name = entity_type.title().replace('_', '')
        
        return template.render(
            entity_type=entity_type,
            class_name=class_name,
            columns=columns
        )
    
    def _create_relationship_template(self, entity_type: str, table: Optional[Table]) -> str:
        """Create intermediate template with relationship handling."""
        template = Template('''
"""
{{ entity_type.title() }} Generator - Intermediate Template with Relationships
This template handles foreign keys and relationships safely.
"""

from faker import Faker
from typing import Dict, List, Any, Optional
import random

class {{ class_name }}Generator:
    """Generate {{ entity_type }} data with relationship support."""
    
    def __init__(self, reference_data: Optional[Dict[str, List[Any]]] = None):
        self.fake = Faker()
        self.reference_data = reference_data or {}
        # Add relationship-specific setup here
    
    def generate(self, count: int = 1) -> list[dict]:
        """Generate {{ entity_type }} records with proper relationships."""
        records = []
        
        for i in range(count):
            record = {
{%- if columns %}
{%- for column in columns %}
                '{{ column.name }}': self._generate_{{ column.name }}(i),
{%- endfor %}
{%- else %}
                'id': i + 1,
                'name': self.fake.name()
{%- endif %}
            }
            records.append(record)
        
        return records
    
    def _get_reference_id(self, table_name: str, default_count: int = 100) -> Any:
        """Get a valid ID from reference data or generate fallback."""
        if table_name in self.reference_data and self.reference_data[table_name]:
            return random.choice(self.reference_data[table_name])
        
        # Fallback: generate reasonable fake ID
        return random.randint(1, default_count)
    
{%- if columns %}
{%- for column in columns %}
    
    def _generate_{{ column.name }}(self, index: int):
        """Generate {{ column.name }} - handles relationships."""
        {% if column.is_foreign_key -%}
        # This is a foreign key - get from reference data
        referenced_table = "{{ column.name.replace('_id', 's') }}"  # Guess table name
        return self._get_reference_id(referenced_table)
        {%- elif column.is_primary_key -%}
        return index + 1
        {%- elif 'name' in column.name -%}
        return self.fake.name()
        {%- elif 'email' in column.name -%}
        return self.fake.unique.email()  # Ensure uniqueness
        {%- else -%}
        # TODO: Implement logic for {{ column.name }}
        return self.fake.text(max_nb_chars=50)
        {%- endif %}
{%- endfor %}
{%- endif %}

# Testing and validation
def validate_{{ entity_type }}_data(records: List[Dict]) -> bool:
    """Validate generated {{ entity_type }} data."""
    for record in records:
        # Add validation rules here
        if not record.get('id'):
            return False
    return True

if __name__ == "__main__":
    # Example with reference data
    reference_data = {
        'users': [1, 2, 3, 4, 5],
        'categories': [1, 2, 3]
    }
    
    generator = {{ class_name }}Generator(reference_data)
    sample_data = generator.generate(10)
    
    if validate_{{ entity_type }}_data(sample_data):
        print(f"✓ Generated {len(sample_data)} valid {{ entity_type }} records")
    else:
        print("✗ Validation failed")
''')
        
        columns = table.columns if table else []
        class_name = entity_type.title().replace('_', '')
        
        return template.render(
            entity_type=entity_type,
            class_name=class_name,
            columns=columns
        )
    
    def _create_advanced_template(self, entity_type: str, table: Optional[Table]) -> str:
        """Create advanced template with schema awareness."""
        template = Template('''
"""
{{ entity_type.title() }} Generator - Advanced Template
Full schema-aware generator with optimization and error handling.
"""

from faker import Faker
from typing import Dict, List, Any, Optional, Set
import random
import logging
from dataclasses import dataclass

@dataclass 
class GenerationContext:
    """Context for advanced generation."""
    batch_size: int
    schema_info: Dict[str, Any]
    validation_rules: List[str]
    performance_mode: bool = False

class {{ class_name }}Generator:
    """Advanced {{ entity_type }} generator with full features."""
    
    def __init__(self, reference_data: Optional[Dict[str, List[Any]]] = None,
                 context: Optional[GenerationContext] = None):
        self.fake = Faker()
        self.reference_data = reference_data or {}
        self.context = context or GenerationContext(batch_size=1000, schema_info={}, validation_rules=[])
        self.logger = logging.getLogger(__name__)
        
        # Performance optimization
        self._id_cache: Set[Any] = set()
        self._email_cache: Set[str] = set()
    
    def generate(self, count: int = 1) -> List[Dict[str, Any]]:
        """Generate optimized {{ entity_type }} records."""
        if self.context.performance_mode and count > 10000:
            return self._generate_bulk(count)
        
        records = []
        batch_size = min(self.context.batch_size, count)
        
        for batch_start in range(0, count, batch_size):
            batch_end = min(batch_start + batch_size, count)
            batch_records = self._generate_batch(batch_start, batch_end)
            
            if self._validate_batch(batch_records):
                records.extend(batch_records)
            else:
                self.logger.warning(f"Batch {batch_start}-{batch_end} validation failed")
                # Generate fallback data
                records.extend(self._generate_fallback_batch(batch_start, batch_end))
        
        return records[:count]  # Ensure exact count
    
    def _generate_batch(self, start_idx: int, end_idx: int) -> List[Dict[str, Any]]:
        """Generate a batch of records efficiently."""
        records = []
        
        for i in range(start_idx, end_idx):
            try:
                record = self._generate_single_record(i)
                records.append(record)
            except Exception as e:
                self.logger.error(f"Failed to generate record {i}: {e}")
                records.append(self._generate_minimal_record(i))
        
        return records
    
    def _generate_single_record(self, index: int) -> Dict[str, Any]:
        """Generate single optimized record."""
        return {
{%- if columns %}
{%- for column in columns %}
            '{{ column.name }}': self._generate_{{ column.name }}_optimized(index),
{%- endfor %}
{%- else %}
            'id': self._generate_unique_id(index),
            'name': self.fake.name(),
            'created_at': self.fake.date_time_this_year().isoformat()
{%- endif %}
        }
    
    def _generate_unique_id(self, index: int) -> int:
        """Generate guaranteed unique ID."""
        candidate = index + 1
        while candidate in self._id_cache:
            candidate += 1
        self._id_cache.add(candidate)
        return candidate
    
    def _generate_bulk(self, count: int) -> List[Dict[str, Any]]:
        """High-performance bulk generation."""
        # TODO: Implement bulk optimization strategies
        # - Pre-calculate reference IDs
        # - Batch faker operations
        # - Use vectorized operations where possible
        return self._generate_batch(0, count)
    
    def _validate_batch(self, records: List[Dict[str, Any]]) -> bool:
        """Validate batch against schema and business rules."""
        if not records:
            return False
            
        # Schema validation
        for record in records:
{%- if columns %}
{%- for column in columns %}
            if not self._validate_{{ column.name }}(record.get('{{ column.name }}')):
                return False
{%- endfor %}
{%- else %}
            pass  # No column-level validation
{%- endif %}

        return True
    
{%- if columns %}
{%- for column in columns %}
    
    def _generate_{{ column.name }}_optimized(self, index: int):
        """Optimized generation for {{ column.name }}."""
        {% if column.is_primary_key -%}
        return self._generate_unique_id(index)
        {%- elif column.is_foreign_key -%}
        # Foreign key with caching
        ref_table = "{{ column.name.replace('_id', 's') }}"
        return self._get_cached_reference_id(ref_table)
        {%- elif 'email' in column.name -%}
        # Unique email with caching
        return self._generate_unique_email()
        {%- else -%}
        # Standard generation for {{ column.name }}
        return self.fake.text(max_nb_chars=50)
        {%- endif %}
    
    def _validate_{{ column.name }}(self, value: Any) -> bool:
        """Validate {{ column.name }} value."""
        {% if not column.nullable -%}
        if value is None:
            return False
        {%- endif %}
        
        # TODO: Add specific validation for {{ column.name }}
        return True
{%- endfor %}
{%- endif %}
    
    def _generate_unique_email(self) -> str:
        """Generate unique email with caching."""
        while True:
            email = self.fake.email()
            if email not in self._email_cache:
                self._email_cache.add(email)
                return email
    
    def _get_cached_reference_id(self, table_name: str) -> Any:
        """Get reference ID with caching optimization."""
        if table_name not in self.reference_data:
            return random.randint(1, 1000)  # Fallback
        
        return random.choice(self.reference_data[table_name])
    
    def _generate_fallback_batch(self, start_idx: int, end_idx: int) -> List[Dict[str, Any]]:
        """Generate simple fallback data when advanced generation fails."""
        return [
            {
                'id': i + 1,
                'fallback_data': f'{{ entity_type }}_{i}',
                'generated_by': 'fallback_generator'
            }
            for i in range(start_idx, end_idx)
        ]
    
    def _generate_minimal_record(self, index: int) -> Dict[str, Any]:
        """Generate minimal valid record as last resort."""
        return {
            'id': index + 1,
            'type': '{{ entity_type }}',
            'status': 'generated'
        }

# Performance testing
def benchmark_{{ entity_type }}_generation():
    """Benchmark generation performance."""
    import time
    
    generator = {{ class_name }}Generator()
    
    # Test different sizes
    sizes = [100, 1000, 10000]
    for size in sizes:
        start = time.time()
        records = generator.generate(size)
        duration = time.time() - start
        
        print(f"Generated {size} {{ entity_type }} records in {duration:.2f}s")
        print(f"Rate: {size/duration:.0f} records/second")

if __name__ == "__main__":
    benchmark_{{ entity_type }}_generation()
''')
        
        columns = table.columns if table else []
        class_name = entity_type.title().replace('_', '')
        
        return template.render(
            entity_type=entity_type,
            class_name=class_name,
            columns=columns
        )
    
    def _create_generator_contribution_template(self, skill_level: str) -> str:
        """Template for contributing new generators."""
        return f"""
# Contributing a New Generator - {skill_level.title()} Level

## Quick Start
1. Copy the appropriate template from `generators/templates/`
2. Implement your generator following the template structure
3. Add tests in `tests/test_your_generator.py`
4. Run validation: `python tools/validate_contribution.py your_file.py`

## Safe Areas for {skill_level.title()} Contributors
- ✅ Edit generator logic within template structure
- ✅ Modify data generation rules
- ✅ Add custom Faker providers
- ✅ Update scenario configurations

## Avoid These Areas
- ❌ Changing core defensive manager logic
- ❌ Modifying schema analysis code
- ❌ Altering validation framework
- ❌ Breaking existing API contracts

## Testing Your Changes
```bash
# Run specific tests
python -m pytest tests/test_your_generator.py -v

# Run full validation
python tools/validate_contribution.py

# Test with sample data
python your_generator.py
```
"""
    
    def _create_scenario_contribution_template(self, skill_level: str) -> str:
        """Template for contributing scenarios."""
        return """
# Contributing Business Scenarios

Business scenarios define how much data to generate for different use cases.

## Template Structure
```yaml
name: "your_scenario_name"
description: "What this scenario represents"

entities:
  users: 100        # Adjust counts as needed
  products: 250
  orders: 150

relationships:
  referential_integrity: true

business_rules:
  - name: "quality_check"
    validations: ["email_valid", "phone_realistic"]
```

## Common Scenarios to Implement
- `demo_presentation`: Small dataset for demos
- `load_testing`: Large dataset for performance testing  
- `edge_cases`: Data with boundary conditions
- `regression_testing`: Consistent data for tests
"""
    
    def _create_validator_contribution_template(self, skill_level: str) -> str:
        """Template for contributing validation rules."""
        return """
# Contributing Validation Rules

Validation rules ensure generated data meets quality standards.

## Basic Validator Template
```python
def validate_your_entity(records: List[Dict]) -> ValidationResult:
    errors = []
    warnings = []
    
    for record in records:
        # Add your validation logic here
        if not record.get('required_field'):
            errors.append(f"Missing required_field in record {record.get('id')}")
    
    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings
    )
```

## Common Validation Patterns
- Required field checks
- Format validation (emails, phones)
- Range validation (prices, dates)
- Relationship consistency
"""
    
    def _create_docs_contribution_template(self, skill_level: str) -> str:
        """Template for contributing documentation."""
        return """
# Contributing Documentation

Help improve project documentation and examples.

## Areas Needing Help
- User guides for different skill levels
- API documentation and examples
- Troubleshooting guides
- Performance optimization tips

## Documentation Structure
```
docs/
├── user_guides/     # How-to guides
├── api/            # API reference
├── examples/       # Code examples
└── troubleshooting/ # Common issues
```

## Writing Guidelines
- Use clear, simple language
- Include code examples
- Test all examples before submitting
- Consider different skill levels
"""
    
    def _create_generic_contribution_template(self, skill_level: str) -> str:
        """Generic contribution template."""
        return f"""
# Contributing to V4 Adaptive Framework - {skill_level.title()} Level

Thank you for contributing! This guide helps you contribute safely and effectively.

## Getting Started
1. Choose an area that matches your skill level
2. Use the appropriate templates
3. Follow the testing guidelines
4. Submit your changes for review

## Your Skill Level: {skill_level.title()}
{self.skill_levels[skill_level]['description']}

Recommended areas: {', '.join(self.skill_levels[skill_level]['safe_areas'])}

## Need Help?
- Check existing examples in the codebase
- Review template files for guidance
- Ask questions in team channels
- Use validation tools to check your work
"""
    
    def create_readme_template(self, schema_info: SchemaInfo) -> str:
        """Create project README template."""
        template = Template('''
# {{ project_name }} - V4 Adaptive Test Data Generator

Auto-generated test data framework for {{ database_name }} database.

## Quick Start

### For Team Members
Choose your contribution level:

- **New to Python**: Edit scenarios in `scenarios/` directory
- **Python comfortable**: Create generators using templates in `generators/templates/`  
- **Database expert**: Enhance schema analysis in `adaptation/`

### Generate Test Data
```bash
# Analyze your database schema
python tools/analyze_schema.py --connection "your_connection_string"

# Generate test data for different scenarios
python tools/generate_data.py --scenario small_store
python tools/generate_data.py --scenario load_testing
```

## Project Structure
```
{{ project_name }}/
├── adaptation/          # Schema analysis and generator creation
├── generators/
│   ├── templates/      # Safe templates for team contributions
│   └── custom/         # Team-created generators
├── scenarios/          # Business scenario configurations
├── tools/              # CLI utilities for team productivity
└── tests/              # Validation and testing
```

## Discovered Database Schema
- **Database**: {{ database_name }}
- **Tables**: {{ table_count }}
- **Entity Types**: {{ entity_types }}
- **Relationships**: {{ relationship_count }}

### Available Entities
{%- for table in tables %}
{%- if table.row_count is none %}
- **{{ table.name }}** ({{ table.entity_type.value }}) - row count unknown
{%- else %}
- **{{ table.name }}** ({{ table.entity_type.value }}) - {{ table.row_count }} existing records
{%- endif %}
{%- endfor %}

## Team Contribution Guide

### Safe Areas (Won't Break Anything)
- Scenario files in `scenarios/`
- Generator templates in `generators/templates/`
- Test data configurations
- Documentation improvements

### Validation Tools
```bash
# Validate your contribution
python tools/validate_contribution.py path/to/your/file.py

# Test data generation
python tools/test_generator.py your_entity_name
```

## Generated Features
✅ Schema analysis complete
✅ Entity type classification
✅ Relationship detection  
✅ Business rule inference
✅ Fallback generators created
✅ Team templates ready
✅ Validation framework active

## Need Help?
- Use templates in `generators/templates/`
- Check `docs/contribution_guide.md`
- Run validation tools before submitting
- Every generator has automatic fallbacks for safety
''')
        
        return template.render(
            project_name=f"{schema_info.database_name}_testdata",
            database_name=schema_info.database_name,
            table_count=len(schema_info.tables),
            entity_types=', '.join(sorted(set(t.entity_type.value for t in schema_info.tables))),
            relationship_count=len(schema_info.relationships),
            tables=schema_info.tables[:10]  # Show first 10 tables
        )