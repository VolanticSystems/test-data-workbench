"""API models for team coordination endpoints."""

from pydantic import BaseModel, ConfigDict, Field
from typing import Dict, List, Any, Optional
from datetime import datetime
from test_data_workbench.core.models import EntityType


class DatabaseConnection(BaseModel):
    """Database connection information."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "connection_string": "postgresql://user:pass@localhost:5432/dbname",
            "timeout": 30,
        }]
    })

    connection_string: str = Field(..., description="Database connection string")
    timeout: Optional[int] = Field(30, description="Connection timeout in seconds")


class SchemaAnalysisRequest(BaseModel):
    """Request for schema analysis."""
    connection: DatabaseConnection
    rapid_mode: bool = Field(True, description="Use rapid analysis for speed")
    max_tables: Optional[int] = Field(20, description="Maximum tables to analyze")


class SchemaAnalysisResponse(BaseModel):
    """Response from schema analysis."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "success": True,
            "database_name": "ecommerce_prod",
            "tables_found": 15,
            "entity_types": {"user": 3, "product": 2, "order": 4},
            "relationships_detected": 12,
            "analysis_time": 25.3,
            "analysis_metadata": {"rapid_mode": True},
        }]
    })

    success: bool
    database_name: str
    tables_found: int
    entity_types: Dict[str, int]
    relationships_detected: int
    analysis_time: float
    analysis_metadata: Dict[str, Any]


class GeneratorCreationRequest(BaseModel):
    """Request for generator creation."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "database_name": "ecommerce_prod",
            "entity_types": ["user", "product", "order"],
            "skill_level": "intermediate",
            "include_relationships": True,
        }]
    })

    database_name: str
    entity_types: List[str]
    skill_level: str = Field("beginner", description="Target skill level for generators")
    include_relationships: bool = Field(True, description="Include relationship handling")


class GeneratorCreationResponse(BaseModel):
    """Response from generator creation."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "success": True,
            "generators_created": 8,
            "fallbacks_created": 8,
            "templates_created": 12,
            "generation_time": 15.7,
            "files": {
                "generators/user_generator.py": "Primary user data generator",
                "generators/templates/user_beginner.py": "Beginner-friendly user template",
            },
        }]
    })

    success: bool
    generators_created: int
    fallbacks_created: int
    templates_created: int
    generation_time: float
    files: Dict[str, str]


class TeamTemplate(BaseModel):
    """Team contribution template."""
    name: str
    skill_level: str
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


class DataGenerationRequest(BaseModel):
    """Request for test data generation."""
    model_config = ConfigDict(populate_by_name=True, json_schema_extra={
        "examples": [{
            "scenario": "small_store",
            "entities": {"users": 100, "products": 250, "orders": 150},
            "format": "json",
            "validate": True,
        }]
    })

    scenario: str = Field("testing", description="Business scenario to generate")
    entities: Optional[Dict[str, int]] = Field(None, description="Custom entity counts")
    format: str = Field("json", description="Output format: json, csv, sql")
    validate_output: bool = Field(True, description="Validate generated data", alias="validate")


class DataGenerationResponse(BaseModel):
    """Response from data generation."""
    success: bool
    records_generated: Dict[str, int]
    generation_time: float
    validation_results: Dict[str, bool]
    download_urls: Dict[str, str]


class ContributionValidationRequest(BaseModel):
    """Request for validating team contributions."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "file_path": "generators/custom_user.py",
            "content": "class CustomUserGenerator: ...",
            "contribution_type": "generator",
        }]
    })

    file_path: str
    content: str
    contribution_type: str


class ContributionValidationResponse(BaseModel):
    """Response from contribution validation."""
    valid: bool
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]
    safe_to_integrate: bool


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    uptime: float
    features_enabled: List[str]
    system_info: Dict[str, Any]


class RapidDeploymentRequest(BaseModel):
    """Request to analyze a schema and write generators for it."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "connection": {
                "connection_string": "postgresql://user:pass@localhost:5432/db",
                "timeout": 30,
            },
            "output_preference": "standard",
            "target_time": 90,
        }]
    })

    connection: DatabaseConnection
    output_preference: str = Field("minimal", description="Output level: minimal, standard, comprehensive")
    target_time: int = Field(90, description="Target completion time in seconds")


class RapidDeploymentResponse(BaseModel):
    """Response from rapid deployment."""
    success: bool
    completion_time: float
    target_achieved: bool
    phase_times: Dict[str, float]
    outputs_created: Dict[str, int]
    ready_for_team: bool
    next_steps: List[str]


class TeamStatusResponse(BaseModel):
    """Team collaboration status."""
    active_contributors: int
    contributions_today: int
    validation_queue: int
    feature_flags: Dict[str, bool]
    system_health: str
    recent_activity: List[Dict[str, Any]]
