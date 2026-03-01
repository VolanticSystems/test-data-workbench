"""API models for team coordination endpoints."""

from pydantic import BaseModel, Field
from typing import Dict, List, Any, Optional
from datetime import datetime
from core.models import EntityType


class DatabaseConnection(BaseModel):
    """Database connection information."""
    connection_string: str = Field(..., description="Database connection string")
    timeout: Optional[int] = Field(30, description="Connection timeout in seconds")
    
    class Config:
        schema_extra = {
            "example": {
                "connection_string": "postgresql://user:pass@localhost:5432/dbname",
                "timeout": 30
            }
        }


class SchemaAnalysisRequest(BaseModel):
    """Request for schema analysis."""
    connection: DatabaseConnection
    rapid_mode: bool = Field(True, description="Use rapid analysis for speed")
    max_tables: Optional[int] = Field(20, description="Maximum tables to analyze")


class SchemaAnalysisResponse(BaseModel):
    """Response from schema analysis."""
    success: bool
    database_name: str
    tables_found: int
    entity_types: Dict[str, int]  # entity_type -> count
    relationships_detected: int
    analysis_time: float
    analysis_metadata: Dict[str, Any]
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "database_name": "ecommerce_prod",
                "tables_found": 15,
                "entity_types": {"user": 3, "product": 2, "order": 4},
                "relationships_detected": 12,
                "analysis_time": 25.3,
                "analysis_metadata": {"rapid_mode": True}
            }
        }


class GeneratorCreationRequest(BaseModel):
    """Request for generator creation."""
    database_name: str
    entity_types: List[str]
    skill_level: str = Field("beginner", description="Target skill level for generators")
    include_relationships: bool = Field(True, description="Include relationship handling")
    
    class Config:
        schema_extra = {
            "example": {
                "database_name": "ecommerce_prod",
                "entity_types": ["user", "product", "order"],
                "skill_level": "intermediate",
                "include_relationships": True
            }
        }


class GeneratorCreationResponse(BaseModel):
    """Response from generator creation."""
    success: bool
    generators_created: int
    fallbacks_created: int
    templates_created: int
    generation_time: float
    files: Dict[str, str]  # filename -> description
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "generators_created": 8,
                "fallbacks_created": 8,
                "templates_created": 12,
                "generation_time": 15.7,
                "files": {
                    "generators/user_generator.py": "Primary user data generator",
                    "generators/templates/user_beginner.py": "Beginner-friendly user template"
                }
            }
        }


class TeamTemplate(BaseModel):
    """Team contribution template."""
    name: str
    skill_level: str  # beginner, intermediate, advanced
    entity_type: str
    description: str
    template_code: str
    safe_areas: List[str]
    avoid_areas: List[str]


class TeamTemplatesResponse(BaseModel):
    """Response with team templates."""
    templates: List[TeamTemplate]
    contribution_guide: str
    readme_content: str
    
    class Config:
        schema_extra = {
            "example": {
                "templates": [
                    {
                        "name": "User Generator - Beginner",
                        "skill_level": "beginner", 
                        "entity_type": "user",
                        "description": "Safe template for generating user data",
                        "template_code": "class UserGenerator: ...",
                        "safe_areas": ["generate_record method", "field customization"],
                        "avoid_areas": ["core validation", "schema analysis"]
                    }
                ]
            }
        }


class DataGenerationRequest(BaseModel):
    """Request for test data generation."""
    scenario: str = Field("testing", description="Business scenario to generate")
    entities: Optional[Dict[str, int]] = Field(None, description="Custom entity counts")
    format: str = Field("json", description="Output format: json, csv, sql")
    validate: bool = Field(True, description="Validate generated data")
    
    class Config:
        schema_extra = {
            "example": {
                "scenario": "small_store",
                "entities": {"users": 100, "products": 250, "orders": 150},
                "format": "json",
                "validate": True
            }
        }


class DataGenerationResponse(BaseModel):
    """Response from data generation."""
    success: bool
    records_generated: Dict[str, int]  # entity -> count
    generation_time: float
    validation_results: Dict[str, bool]  # entity -> validation_passed
    download_urls: Dict[str, str]  # format -> url
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "records_generated": {"users": 100, "products": 250, "orders": 150},
                "generation_time": 45.2,
                "validation_results": {"users": True, "products": True, "orders": True},
                "download_urls": {
                    "json": "/download/test_data.json",
                    "csv": "/download/test_data.zip"
                }
            }
        }


class ContributionValidationRequest(BaseModel):
    """Request for validating team contributions."""
    file_path: str
    content: str
    contribution_type: str  # generator, scenario, validator
    
    class Config:
        schema_extra = {
            "example": {
                "file_path": "generators/custom_user.py",
                "content": "class CustomUserGenerator: ...",
                "contribution_type": "generator"
            }
        }


class ContributionValidationResponse(BaseModel):
    """Response from contribution validation."""
    valid: bool
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]
    safe_to_integrate: bool
    
    class Config:
        schema_extra = {
            "example": {
                "valid": True,
                "errors": [],
                "warnings": ["Consider adding email validation"],
                "suggestions": ["Add unit tests", "Document custom fields"],
                "safe_to_integrate": True
            }
        }


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    uptime: float
    features_enabled: List[str]
    system_info: Dict[str, Any]
    
    class Config:
        schema_extra = {
            "example": {
                "status": "healthy",
                "version": "4.0.0",
                "uptime": 3600.5,
                "features_enabled": ["schema_analysis", "generator_creation", "team_templates"],
                "system_info": {"python_version": "3.11", "memory_usage": "256MB"}
            }
        }


class RapidDeploymentRequest(BaseModel):
    """Request for 90-second rapid deployment."""
    connection: DatabaseConnection
    output_preference: str = Field("minimal", description="Output level: minimal, standard, comprehensive")
    target_time: int = Field(90, description="Target completion time in seconds")
    
    class Config:
        schema_extra = {
            "example": {
                "connection": {
                    "connection_string": "postgresql://user:pass@localhost:5432/db",
                    "timeout": 30
                },
                "output_preference": "standard",
                "target_time": 90
            }
        }


class RapidDeploymentResponse(BaseModel):
    """Response from rapid deployment."""
    success: bool
    completion_time: float
    target_achieved: bool
    phase_times: Dict[str, float]
    outputs_created: Dict[str, int]  # output_type -> count
    ready_for_team: bool
    next_steps: List[str]
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "completion_time": 87.3,
                "target_achieved": True,
                "phase_times": {
                    "schema_discovery": 28.1,
                    "generator_creation": 31.7,
                    "template_generation": 27.5
                },
                "outputs_created": {
                    "generators": 8,
                    "templates": 15,
                    "configs": 6
                },
                "ready_for_team": True,
                "next_steps": [
                    "Review generated files",
                    "Customize templates for your needs", 
                    "Run validation tests"
                ]
            }
        }


class TeamStatusResponse(BaseModel):
    """Team collaboration status."""
    active_contributors: int
    contributions_today: int
    validation_queue: int
    feature_flags: Dict[str, bool]
    system_health: str
    recent_activity: List[Dict[str, Any]]
    
    class Config:
        schema_extra = {
            "example": {
                "active_contributors": 5,
                "contributions_today": 12,
                "validation_queue": 3,
                "feature_flags": {"advanced_generation": True, "experimental": False},
                "system_health": "excellent",
                "recent_activity": [
                    {"user": "alice", "action": "created user generator", "timestamp": "2024-01-01T10:30:00Z"}
                ]
            }
        }