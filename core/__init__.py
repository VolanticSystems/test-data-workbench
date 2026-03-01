"""Core V4 Adaptive Framework - Team-Resilient Schema Analysis System."""

from .models import SchemaInfo, EntityType, BusinessRule, Table, Relationship
from .feature_flags import FeatureFlags

__version__ = "4.0.0"
__all__ = ["SchemaInfo", "EntityType", "BusinessRule", "Table", "Relationship", "FeatureFlags"]