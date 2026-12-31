"""Request and response models for the API."""

from urllib.parse import unquote

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from typing import Annotated, Any, Dict, List, Literal, Optional

from sqlalchemy.engine import make_url


class RequestModel(BaseModel):
    """Refuses unknown fields. Ignoring a misspelled metadata_only would read data that should not be read."""
    model_config = ConfigDict(extra="forbid")


class DatabaseConnection(RequestModel):
    """Database connection information."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "connection_string": "postgresql://user:pass@localhost:5432/dbname",
            "timeout": 30,
        }]
    })

    # Secret, so that the password in it never appears in a response or a log.
    connection_string: SecretStr = Field(..., description="Database connection string")
    timeout: int = Field(30, ge=1, le=300, description="Seconds to wait for a PostgreSQL connection")

    @field_validator("connection_string")
    @classmethod
    def refuse_network_files(cls, value: SecretStr) -> SecretStr:
        """A SQLite path on another machine would make this one log in there."""
        try:
            url = make_url(value.get_secret_value())
        except Exception:
            return value  # Reported when connecting, without repeating the value.
        path = unquote(url.database or "").replace("\\", "/")
        if url.get_backend_name() == "sqlite" and path.startswith(("//", "/??/")):
            raise ValueError("SQLite files on network paths are not supported")
        return value


class SchemaAnalysisRequest(RequestModel):
    """Request for schema analysis."""
    connection: DatabaseConnection
    metadata_only: bool = Field(False, description="Read structure only, never table contents")
    database_schema: Optional[str] = Field(None, description="A database schema other than the default one")


class SchemaAnalysisResponse(BaseModel):
    """Response from schema analysis."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "success": True,
            "analysis_id": "5f0c2a7e9b1d4c3f8a6e0d2b7c4f1a9e",
            "database_name": "shop",
            "tables_found": 15,
            "entity_types": {"user": 3, "product": 2, "order": 4},
            "relationships_detected": 12,
            "analysis_time": 25.3,
            "analysis_metadata": {"total_tables": 15, "metadata_only": False},
        }]
    })

    success: bool
    analysis_id: Optional[str] = Field(..., description="Pass this to the generator endpoints")
    database_name: str
    tables_found: int
    entity_types: Dict[str, int]
    relationships_detected: int
    analysis_time: float
    analysis_metadata: Dict[str, Any]


class GeneratorCreationRequest(RequestModel):
    """Request for generator creation."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "database_name": "shop",
            "entity_types": ["user", "product", "order"],
            "skill_level": "intermediate",
            "include_relationships": True,
        }]
    })

    analysis_id: Optional[str] = Field(None, description="Id returned by POST /v4/schema/analyze")
    database_name: Optional[str] = Field(None, description="Database name, instead of analysis_id")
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
    warnings: List[str] = Field(default_factory=list)


class StarterTemplate(BaseModel):
    """Starting template for a generator."""
    name: str
    skill_level: str
    entity_type: str
    description: str
    template_code: str
    safe_areas: List[str]


class TemplatesResponse(BaseModel):
    """Starting templates and how to use them."""
    templates: List[StarterTemplate]
    contribution_guide: str


class DataGenerationRequest(RequestModel):
    """Request for test data generation."""
    model_config = ConfigDict(populate_by_name=True, json_schema_extra={
        "examples": [{
            "database_name": "shop",
            "entities": {"users": 100, "products": 250, "orders": 150},
            "format": "json",
            "validate": True,
        }]
    })

    analysis_id: Optional[str] = Field(None, description="Id returned by POST /v4/schema/analyze")
    database_name: Optional[str] = Field(None, description="Database name, instead of analysis_id; the latest analysis if both are omitted")
    seed: Optional[int] = Field(None, description="The same seed gives the same rows")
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


class ContributionValidationRequest(RequestModel):
    """A generator or scenario to check."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "file_path": "generators/custom_user.py",
            "content": "class CustomUserGenerator: ...",
            "contribution_type": "generator",
        }]
    })

    file_path: str = Field(..., max_length=1000)
    content: str = Field(..., max_length=200_000)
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


class RapidDeploymentRequest(RequestModel):
    """Request to analyze a schema and write generators for it."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "connection": {
                "connection_string": "postgresql://user:pass@localhost:5432/db",
                "timeout": 30,
            },
            "target_time": 90,
        }]
    })

    connection: DatabaseConnection
    metadata_only: bool = Field(False, description="Read structure only, never table contents")
    database_schema: Optional[str] = Field(None, description="A database schema other than the default one")
    target_time: int = Field(90, description="Target completion time in seconds")


class RapidDeploymentResponse(BaseModel):
    """Response from rapid deployment."""
    success: bool
    deployment_id: str
    completion_time: float
    target_achieved: bool
    phase_times: Dict[str, float]
    outputs_created: Dict[str, int]
    next_steps: List[str]
    output_directory: Optional[str] = None
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
