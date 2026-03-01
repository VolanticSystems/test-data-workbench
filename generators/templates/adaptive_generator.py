"""
Level 3: Adaptive Generator Template  
Advanced template with schema awareness, optimization, and error handling.

For experienced developers who want full control and performance.
"""

from faker import Faker
from typing import Dict, List, Any, Optional, Set, Tuple
import random
import logging
import time
from dataclasses import dataclass
from abc import ABC, abstractmethod

@dataclass
class SchemaInfo:
    """Schema information for adaptive generation."""
    table_name: str
    columns: Dict[str, str]  # column_name -> data_type
    constraints: Dict[str, Any]
    relationships: List[Dict[str, str]]
    sample_data: Dict[str, List[Any]] = None

@dataclass  
class GenerationMetrics:
    """Performance and quality metrics."""
    records_generated: int = 0
    generation_time: float = 0.0
    validation_failures: int = 0
    fallback_usage: int = 0
    unique_violations: int = 0

class AdaptiveEntityGenerator(ABC):
    """
    Advanced adaptive generator base class.
    
    Features:
    - Schema-aware field generation
    - Performance optimization
    - Automatic error recovery
    - Unique constraint handling
    - Business rule validation
    """
    
    def __init__(self, 
                 schema_info: Optional[SchemaInfo] = None,
                 reference_data: Optional[Dict[str, List[Any]]] = None,
                 performance_mode: bool = False):
        """
        Initialize adaptive generator.
        
        Args:
            schema_info: Database schema information
            reference_data: Reference data for foreign keys
            performance_mode: Enable performance optimizations
        """
        self.fake = Faker()
        self.schema_info = schema_info
        self.reference_data = reference_data or {}
        self.performance_mode = performance_mode
        
        # Performance caches
        self._unique_values: Dict[str, Set[Any]] = {}
        self._reference_cache: Dict[str, List[Any]] = {}
        self._generation_cache: Dict[str, Any] = {}
        
        # Metrics and logging
        self.metrics = GenerationMetrics()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # Initialize from schema
        if schema_info:
            self._analyze_schema()
    
    @abstractmethod
    def get_entity_name(self) -> str:
        """Return the entity name (e.g., 'user', 'product')."""
        pass
    
    @abstractmethod  
    def generate_core_fields(self, index: int) -> dict:
        """
        Generate core business fields for this entity.
        
        Must be implemented by subclass.
        """
        pass
    
    def generate(self, count: int = 1) -> List[dict]:
        """Generate records with full adaptive features."""
        start_time = time.time()
        records = []
        
        try:
            if self.performance_mode and count > 10000:
                records = self._bulk_generate(count)
            else:
                records = self._standard_generate(count)
            
            # Post-processing
            records = self._post_process_records(records)
            
            # Update metrics
            self.metrics.records_generated = len(records)
            self.metrics.generation_time = time.time() - start_time
            
            self.logger.info(f"Generated {len(records)} {self.get_entity_name()} records in {self.metrics.generation_time:.2f}s")
            
        except Exception as e:
            self.logger.error(f"Generation failed: {e}")
            records = self._emergency_fallback(count)
            
        return records
    
    def _standard_generate(self, count: int) -> List[dict]:
        """Standard generation with full validation."""
        records = []
        
        for i in range(count):
            try:
                record = self._generate_single_record(i)
                
                if self._validate_record(record):
                    records.append(record)
                else:
                    self.metrics.validation_failures += 1
                    # Try to fix and retry once
                    fixed_record = self._fix_record(record, i)
                    if self._validate_record(fixed_record):
                        records.append(fixed_record)
                    else:
                        records.append(self._fallback_record(i))
                        self.metrics.fallback_usage += 1
                        
            except Exception as e:
                self.logger.warning(f"Failed to generate record {i}: {e}")
                records.append(self._fallback_record(i))
                self.metrics.fallback_usage += 1
        
        return records
    
    def _generate_single_record(self, index: int) -> dict:
        """Generate a single record with full schema awareness."""
        # Start with core business fields
        record = self.generate_core_fields(index)
        
        # Add schema-derived fields
        if self.schema_info:
            record.update(self._generate_schema_fields(index))
        
        # Add system fields
        record.update(self._generate_system_fields(index))
        
        # Handle relationships
        record.update(self._generate_relationship_fields(index))
        
        return record
    
    def _generate_schema_fields(self, index: int) -> dict:
        """Generate fields based on detected schema."""
        fields = {}
        
        if not self.schema_info:
            return fields
        
        for column_name, data_type in self.schema_info.columns.items():
            if column_name not in fields:  # Don't override core fields
                fields[column_name] = self._generate_typed_value(
                    column_name, data_type, index
                )
        
        return fields
    
    def _generate_typed_value(self, column_name: str, data_type: str, index: int) -> Any:
        """Generate value based on column name and data type."""
        # Use sample data if available
        if (self.schema_info and self.schema_info.sample_data and 
            column_name in self.schema_info.sample_data):
            sample_values = self.schema_info.sample_data[column_name]
            if sample_values:
                return random.choice(sample_values)
        
        # Generate by name patterns
        col_lower = column_name.lower()
        
        if 'email' in col_lower:
            return self._generate_unique_email()
        elif 'phone' in col_lower:
            return self.fake.phone_number()
        elif 'name' in col_lower and 'first' in col_lower:
            return self.fake.first_name()
        elif 'name' in col_lower and 'last' in col_lower:
            return self.fake.last_name()
        elif 'address' in col_lower:
            return self.fake.address()
        elif 'city' in col_lower:
            return self.fake.city()
        elif 'country' in col_lower:
            return self.fake.country()
        elif 'url' in col_lower:
            return self.fake.url()
        elif 'description' in col_lower:
            return self.fake.text(max_nb_chars=200)
        
        # Generate by data type
        if 'int' in data_type.lower():
            return self.fake.random_int(1, 1000000)
        elif 'decimal' in data_type.lower() or 'numeric' in data_type.lower():
            return round(self.fake.pydecimal(left_digits=5, right_digits=2), 2)
        elif 'bool' in data_type.lower():
            return self.fake.boolean()
        elif 'date' in data_type.lower():
            return self.fake.date_time_this_year().isoformat()
        elif 'uuid' in data_type.lower():
            return str(self.fake.uuid4())
        else:
            return self.fake.text(max_nb_chars=50)
    
    def _generate_system_fields(self, index: int) -> dict:
        """Generate common system fields."""
        return {
            'created_at': self.fake.date_time_this_year().isoformat(),
            'updated_at': self.fake.date_time_this_month().isoformat(),
        }
    
    def _generate_relationship_fields(self, index: int) -> dict:
        """Generate foreign key relationships."""
        fields = {}
        
        if not self.schema_info or not self.schema_info.relationships:
            return fields
        
        for relationship in self.schema_info.relationships:
            ref_table = relationship.get('referenced_table')
            ref_column = relationship.get('column')
            
            if ref_table and ref_column:
                fields[ref_column] = self._get_cached_reference_id(ref_table)
        
        return fields
    
    def _generate_unique_email(self) -> str:
        """Generate unique email with collision detection."""
        if 'email' not in self._unique_values:
            self._unique_values['email'] = set()
        
        max_attempts = 100
        for _ in range(max_attempts):
            email = self.fake.email()
            if email not in self._unique_values['email']:
                self._unique_values['email'].add(email)
                return email
        
        # Fallback with guaranteed uniqueness
        self.metrics.unique_violations += 1
        timestamp = int(time.time() * 1000000)  # microseconds
        return f"user_{timestamp}@example.com"
    
    def _get_cached_reference_id(self, table_name: str) -> Any:
        """Get reference ID with performance caching."""
        # Use cache for repeated lookups
        if table_name not in self._reference_cache:
            if table_name in self.reference_data:
                self._reference_cache[table_name] = self.reference_data[table_name]
            else:
                # Generate fallback reference IDs
                self._reference_cache[table_name] = list(range(1, 101))
        
        return random.choice(self._reference_cache[table_name])
    
    def _validate_record(self, record: dict) -> bool:
        """Comprehensive record validation."""
        # Basic validation
        if not record or not record.get('id'):
            return False
        
        # Schema validation
        if self.schema_info:
            for column, data_type in self.schema_info.columns.items():
                if column in record:
                    if not self._validate_field_type(record[column], data_type):
                        return False
        
        # Business rule validation
        return self._validate_business_rules(record)
    
    def _validate_field_type(self, value: Any, data_type: str) -> bool:
        """Validate field matches expected data type."""
        if value is None:
            return True  # Assume nullable unless specified
        
        data_type_lower = data_type.lower()
        
        if 'int' in data_type_lower:
            return isinstance(value, int)
        elif 'decimal' in data_type_lower or 'numeric' in data_type_lower:
            return isinstance(value, (int, float))
        elif 'bool' in data_type_lower:
            return isinstance(value, bool)
        elif 'char' in data_type_lower or 'text' in data_type_lower:
            return isinstance(value, str)
        
        return True  # Default to valid for unknown types
    
    def _validate_business_rules(self, record: dict) -> bool:
        """Validate business rules specific to entity."""
        # Override in subclass for entity-specific rules
        return True
    
    def _fix_record(self, record: dict, index: int) -> dict:
        """Attempt to fix validation failures."""
        fixed_record = record.copy()
        
        # Fix missing ID
        if not fixed_record.get('id'):
            fixed_record['id'] = index + 1
        
        # Fix invalid emails
        if 'email' in fixed_record and '@' not in str(fixed_record['email']):
            fixed_record['email'] = self._generate_unique_email()
        
        # Add entity-specific fixes in subclass
        return self._apply_entity_fixes(fixed_record, index)
    
    def _apply_entity_fixes(self, record: dict, index: int) -> dict:
        """Apply entity-specific fixes. Override in subclass."""
        return record
    
    def _fallback_record(self, index: int) -> dict:
        """Generate minimal valid fallback record."""
        return {
            'id': index + 1,
            'entity_type': self.get_entity_name(),
            'fallback_generated': True,
            'created_at': self.fake.date_time_this_year().isoformat()
        }
    
    def _bulk_generate(self, count: int) -> List[dict]:
        """High-performance bulk generation."""
        self.logger.info(f"Using bulk generation for {count} records")
        
        # Pre-calculate common values
        batch_size = 10000
        records = []
        
        for batch_start in range(0, count, batch_size):
            batch_end = min(batch_start + batch_size, count)
            batch_records = []
            
            for i in range(batch_start, batch_end):
                record = self._generate_single_record(i)
                batch_records.append(record)
            
            records.extend(batch_records)
            
            if batch_start % 50000 == 0:
                self.logger.info(f"Generated {batch_start} records...")
        
        return records
    
    def _post_process_records(self, records: List[dict]) -> List[dict]:
        """Apply post-processing rules."""
        # Remove duplicates if any
        seen_ids = set()
        unique_records = []
        
        for record in records:
            record_id = record.get('id')
            if record_id not in seen_ids:
                seen_ids.add(record_id)
                unique_records.append(record)
        
        return unique_records
    
    def _emergency_fallback(self, count: int) -> List[dict]:
        """Last resort fallback when everything fails."""
        return [
            {
                'id': i + 1,
                'emergency_fallback': True,
                'entity_type': self.get_entity_name()
            }
            for i in range(count)
        ]
    
    def _analyze_schema(self) -> None:
        """Analyze schema for optimization opportunities."""
        if not self.schema_info:
            return
        
        # Analyze column patterns
        self.logger.info(f"Analyzing schema for {self.schema_info.table_name}")
        self.logger.info(f"Columns: {list(self.schema_info.columns.keys())}")
        self.logger.info(f"Relationships: {len(self.schema_info.relationships)}")
    
    def get_performance_report(self) -> dict:
        """Get detailed performance metrics."""
        return {
            'entity_name': self.get_entity_name(),
            'records_generated': self.metrics.records_generated,
            'generation_time': self.metrics.generation_time,
            'records_per_second': self.metrics.records_generated / max(self.metrics.generation_time, 0.001),
            'validation_failures': self.metrics.validation_failures,
            'fallback_usage': self.metrics.fallback_usage,
            'unique_violations': self.metrics.unique_violations,
            'cache_sizes': {
                'unique_values': sum(len(s) for s in self._unique_values.values()),
                'reference_cache': sum(len(refs) for refs in self._reference_cache.values())
            }
        }


# Example implementation
class ExampleUserGenerator(AdaptiveEntityGenerator):
    """Example implementation of adaptive generator."""
    
    def get_entity_name(self) -> str:
        return "user"
    
    def generate_core_fields(self, index: int) -> dict:
        """Generate core user fields."""
        return {
            'id': index + 1,
            'username': f"user_{index}_{self.fake.user_name()}",
            'first_name': self.fake.first_name(),
            'last_name': self.fake.last_name(),
            'email': self._generate_unique_email(),
            'is_active': random.choice([True, True, True, False])  # 75% active
        }
    
    def _validate_business_rules(self, record: dict) -> bool:
        """User-specific validation rules."""
        # Username must be unique and valid
        if 'username' in record and len(record['username']) < 3:
            return False
        
        # Email must be valid
        if 'email' in record and '@' not in record['email']:
            return False
        
        return True


# Testing
if __name__ == "__main__":
    # Test with schema info
    schema = SchemaInfo(
        table_name="users",
        columns={
            "id": "integer",
            "username": "varchar(50)",
            "email": "varchar(100)",
            "first_name": "varchar(50)",
            "last_name": "varchar(50)",
            "is_active": "boolean",
            "created_at": "timestamp"
        },
        constraints={},
        relationships=[]
    )
    
    generator = ExampleUserGenerator(schema_info=schema, performance_mode=False)
    
    print("=== Testing Adaptive Generator ===")
    records = generator.generate(5)
    
    for i, record in enumerate(records):
        print(f"{i+1}. {record}")
    
    print("\n=== Performance Report ===")
    report = generator.get_performance_report()
    for key, value in report.items():
        print(f"{key}: {value}")
    
    print("\n✅ Adaptive generator template working!")