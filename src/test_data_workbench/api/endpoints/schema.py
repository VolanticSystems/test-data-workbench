"""Schema analysis endpoints."""

import asyncio
import time

from fastapi import APIRouter, HTTPException

from ..analyses import AmbiguousName, StoredAnalysis, analyses
from ..models import SchemaAnalysisRequest, SchemaAnalysisResponse
from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer, discovery_problem

router = APIRouter()


# Handlers that do blocking work are plain functions. FastAPI runs those in a
# thread, so a slow database does not stop the server from answering others.

@router.post("/analyze", response_model=SchemaAnalysisResponse)
def analyze_production_schema(request: SchemaAnalysisRequest):
    """
    Read a database's structure and remember it for later requests.

    Always reads the database again, so changes to it are picked up. A database
    that cannot be read gives `success: false` with the reason in
    `analysis_metadata.error`.
    """
    started = time.perf_counter()
    connection_string = request.connection.connection_string.get_secret_value()
    schema = asyncio.run(SchemaAnalyzer().analyze_production_schema(
        connection_string,
        metadata_only=request.metadata_only,
        schema=request.database_schema,
        timeout=request.connection.timeout,
    ))
    elapsed = time.perf_counter() - started

    problem = discovery_problem(schema)
    if problem:
        return SchemaAnalysisResponse(
            success=False, analysis_id=None, database_name="unknown", tables_found=0, entity_types={},
            relationships_detected=0, analysis_time=elapsed, analysis_metadata={"error": problem})

    entity_types = {}
    for table in schema.tables:
        entity_types[table.entity_type.value] = entity_types.get(table.entity_type.value, 0) + 1

    response = SchemaAnalysisResponse(
        success=True,
        analysis_id=analyses.new_id(),
        database_name=schema.database_name,
        tables_found=len(schema.tables),
        entity_types=entity_types,
        relationships_detected=len(schema.relationships),
        analysis_time=elapsed,
        analysis_metadata=schema.analysis_metadata,
    )
    analyses.add((connection_string, request.database_schema), StoredAnalysis(schema, response))
    return response


@router.get("/analyze/{name_or_id}", response_model=SchemaAnalysisResponse)
def get_cached_analysis(name_or_id: str):
    """Return a remembered analysis by its id or database name."""
    try:
        found = analyses.find(name_or_id)
    except AmbiguousName as error:
        raise HTTPException(status_code=409, detail=str(error))
    if found is None:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis found for '{name_or_id}'. Run POST /v4/schema/analyze first.")
    return found.response


@router.delete("/analyze/cache")
def clear_analysis_cache():
    """Forget all remembered analyses."""
    return {"message": f"Cleared {analyses.clear()} cached analyses", "cache_now_empty": True}


@router.get("/status")
def schema_analysis_status():
    """How many analyses are remembered, and of which databases."""
    return {
        "status": "operational",
        "feature": "schema_analysis",
        "cache_info": {"cached_analyses": len(analyses), "databases_analyzed": analyses.names()},
    }
