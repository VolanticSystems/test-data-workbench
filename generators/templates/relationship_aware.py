"""
Level 2: Relationship-Aware Generator Template
For intermediate users - handles foreign keys and dependencies.

Instructions:
1. Replace 'Entity' with your entity name
2. Update DEPENDENCIES list with tables this entity references
3. Implement generate_record() with your business logic
4. Test with reference data
"""

from faker import Faker
import random
from typing import Dict, List, Any, Optional

class EntityGenerator:
    """Relationship-aware generator template."""
    
    # List tables this entity depends on (foreign keys)
    DEPENDENCIES = [
        # 'users',     # if this entity has user_id
        # 'categories', # if this entity has category_id
    ]
    
    def __init__(self, reference_data: Optional[Dict[str, List[Any]]] = None):
        """
        Initialize generator with reference data.
        
        Args:
            reference_data: Dictionary of {table_name: [list_of_ids]}
        """
        self.fake = Faker()
        self.reference_data = reference_data or {}
        
        # Validate we have required reference data
        self._validate_dependencies()
    
    def generate(self, count: int = 1) -> list[dict]:
        """Generate entity records with proper relationships."""
        records = []
        
        for i in range(count):
            record = self.generate_record(i)
            
            # Validate record has required relationships
            if self._validate_record(record):
                records.append(record)
            else:
                # Generate fallback record if validation fails
                records.append(self._generate_fallback_record(i))
        
        return records
    
    def generate_record(self, index: int) -> dict:
        """
        Generate a single record with relationships.
        
        MODIFY THIS METHOD for your entity.
        """
        return {
            'id': index + 1,
            
            # Example foreign key relationships:
            # 'user_id': self._get_reference_id('users'),
            # 'category_id': self._get_reference_id('categories'),
            
            # Regular fields:
            'name': self.fake.catch_phrase(),
            'description': self.fake.text(max_nb_chars=200),
            'status': random.choice(['active', 'inactive', 'pending']),
            'created_at': self.fake.date_time_this_year().isoformat(),
            
            # Add your custom fields here
        }
    
    def _get_reference_id(self, table_name: str) -> Any:
        """
        Get a valid ID from reference data.
        
        Args:
            table_name: Name of referenced table
            
        Returns:
            Valid ID from reference data, or fallback ID
        """
        if table_name in self.reference_data and self.reference_data[table_name]:
            return random.choice(self.reference_data[table_name])
        
        # Fallback if no reference data available
        print(f"⚠️  Warning: No reference data for {table_name}, using fallback ID")
        return random.randint(1, 100)
    
    def _validate_dependencies(self) -> None:
        """Check that required reference data is available."""
        missing_deps = []
        
        for dep in self.DEPENDENCIES:
            if dep not in self.reference_data or not self.reference_data[dep]:
                missing_deps.append(dep)
        
        if missing_deps:
            print(f"⚠️  Warning: Missing reference data for: {missing_deps}")
            print("   Generator will use fallback IDs")
    
    def _validate_record(self, record: dict) -> bool:
        """
        Validate that generated record is valid.
        
        Add your validation rules here.
        """
        # Basic validation
        if not record.get('id'):
            return False
        
        # Add custom validation:
        # if not record.get('required_field'):
        #     return False
        
        return True
    
    def _generate_fallback_record(self, index: int) -> dict:
        """Generate simple fallback record when validation fails."""
        return {
            'id': index + 1,
            'name': f'Entity_{index}',
            'status': 'generated',
            'fallback': True
        }

# Testing with reference data
def test_with_reference_data():
    """Test generator with sample reference data."""
    
    # Sample reference data (replace with real data)
    reference_data = {
        'users': [1, 2, 3, 4, 5],
        'categories': [10, 20, 30]
    }
    
    generator = EntityGenerator(reference_data)
    records = generator.generate(3)
    
    print("Generated records with reference data:")
    for record in records:
        print(f"  {record}")
    
    return records

def test_without_reference_data():
    """Test generator without reference data (fallback mode)."""
    
    generator = EntityGenerator()
    records = generator.generate(3)
    
    print("Generated records with fallback data:")
    for record in records:
        print(f"  {record}")
    
    return records

# Run tests
if __name__ == "__main__":
    print("=== Testing Relationship-Aware Generator ===")
    print()
    
    print("Test 1: With reference data")
    test_with_reference_data()
    print()
    
    print("Test 2: Without reference data (fallback mode)")
    test_without_reference_data()
    print()
    
    print("✅ Template working! Customize for your entity's relationships.")