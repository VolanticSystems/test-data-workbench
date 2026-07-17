"""
Level 1: Basic Entity Generator Template
Perfect for beginners - safe to modify, hard to break.

Instructions:
1. Replace 'Entity' with your actual entity name (User, Product, etc.)
2. Modify the generate_record() method with your data logic
3. Test by running: python basic_entity.py
4. Copy this file to create new generators
"""

from faker import Faker
import random
from datetime import datetime

class EntityGenerator:
    """Basic entity generator template - safe for beginners."""
    
    def __init__(self):
        self.fake = Faker()
    
    def generate(self, count: int = 1) -> list[dict]:
        """
        Generate entity records.
        
        Args:
            count: Number of records to create
            
        Returns:
            List of dictionaries with entity data
        """
        records = []
        
        for i in range(count):
            record = self.generate_record(i)
            records.append(record)
        
        return records
    
    def generate_record(self, index: int) -> dict:
        """
        Generate a single record - MODIFY THIS METHOD.
        
        Args:
            index: Record number (0, 1, 2, ...)
            
        Returns:
            Dictionary with your entity data
        """
        # TODO: Replace this with your entity's fields
        return {
            'id': index + 1,
            'name': self.fake.name(),
            'email': self.fake.email(),
            'created_at': datetime.now().isoformat(),
            
            # Add more fields here:
            # 'phone': self.fake.phone_number(),
            # 'address': self.fake.address(),
            # 'age': random.randint(18, 80),
        }

# Test your generator (safe to run)
if __name__ == "__main__":
    generator = EntityGenerator()
    
    # Generate 5 sample records
    sample_data = generator.generate(5)
    
    print(f"Generated {len(sample_data)} records:")
    for i, record in enumerate(sample_data):
        print(f"{i+1}. {record}")
    
    print("\n✅ Template working! Now customize it for your entity.")