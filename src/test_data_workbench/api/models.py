"""Request and response models for the API."""

from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, Any, Dict, List, Literal, Optional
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
            "database_name": "shop",
            "entity_types": ["user", "product", "order"],
            "skill_level": "intermediate",
            "include_relationships": True,
        }]
    })

    database_name: str = Field(..., description="Name returned by POST /v4/schema/analyze")
    entity_types: List[str] = Field(
        default_factory=list, description="Entity types or table names; empty for every table")
    skill_level: Literal["beginner", "intermediate", "advanced"] = Field(
        "beginner", description="Which starting template to include")
    include_relationships: bool = Field(True, description="Fill foreign keys from the tables they refer to")


class GeneratorCreationResponse(BaseModel):
    """Response from generator creation."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "success": True,
            "generators_created": 1,
            "fallbacks_created": 0,
            "templates_created": 1,
            "generation_time": 0.02,
            "files": {
                "generators/users.py": "class UsersGenerator: ...",
                "generators/templates/users_beginner.py": "class UsersGenerator: ...",
            },
        }]
    })

    success: bool
    generators_created: int
    fallbacks_created: int
    templates_created: int
    generation_time: float
    files: Dict[str, str] = Field(..., description="Path to source code")


class TeamTemplate(BaseModel):
    """Starting template for a generator."""
    name: str
    skill_level: str
    entity_type: str
    description: str
    template_code: str
    safe_areas: List[str]


class TeamTemplatesResponse(BaseModel):
    """Starting templates and how to use them."""
    templates: List[TeamTemplate]
    contribution_guide: str


class DataGenerationRequest(BaseModel):
    """Request for test data generation."""
    model_config = ConfigDict(populate_by_name=True, json_schema_extra={
        "examples": [{
            "database_name": "shop",
            "entities": {"users": 100, "products": 250, "orders": 150},
            "format": "json",
            "validate": True,
        }]
    })

    database_name: Optional[str] = Field(None, description="An analyzed database; the latest one if omitted")
    scenario: str = Field("testing", description="Scenario that sets the counts when entities is omitted")
    entities: Optional[Dict[str, Annotated[int, Field(ge=1)]]] = Field(None, description="Table name to row count")
    format: Literal["json", "csv", "sql"] = Field("json", description="Output format")
    validate_output: bool = Field(True, description="Validate generated data", alias="validate")


class DataGenerationResponse(BaseModel):
    """Response from data generation."""
    success: bool
    records_generated: Dict[str, int]
    generation_time: float
    validation_results: Dict[str, bool]
    errors: List[str]
    data: Dict[str, Any] = Field(..., description="Rows per table: a list for json, text for csv and sql")


class ContributionValidationRequest(BaseModel):
    """A generator or scenario to check."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "file_path": "generators/custom_user.py",
            "content": "class CustomUserGenerator: ...",
            "contribution_type": "generator",
        }]
    })

    file_path: str
    content: str
    contribution_type: Literal["generator", "scenario"]


class ContributionValidationResponse(BaseModel):
    """Response from contribution validation."""
    valid: bool
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]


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
    output_directory: Optional[str] = None
    errors: List[str] = Field(default_factory=list)
