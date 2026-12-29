"""Schema analysis endpoints."""

import logging
import time
from fastapi import APIRouter, HTTPException

from ..analyses import StoredAnalysis, analyses
from ..models import SchemaAnalysisRequest, SchemaAnalysisResponse
from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer, SchemaDiscoveryError, discovery_problem

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/analyze", response_model=SchemaAnalysisResponse)
async def analyze_production_schema(request: SchemaAnalysisRequest):
    """
    Analyze unknown database schema and return generator strategy.
    
    This endpoint performs rapid schema analysis to understand the structure
    of an unknown production database for test data generation.
    """
    
    try:
        logger.info(f"Starting schema analysis for database")
        
        # Check cache first
        cached = analyses.get(request.connection.connection_string)
        if cached:
            logger.info("Returning cached schema analysis")
            return cached.response
        
        # Perform analysis
        started = time.perf_counter()
        analyzer = SchemaAnalyzer()
        schema_info = await analyzer.analyze_production_schema(
            request.connection.connection_string
        )
        
        # The analyzer reports a failed connection as an empty schema with an error.
        problem = discovery_problem(schema_info)
        if problem:
            raise SchemaDiscoveryError(problem)

        # Count entity types
        entity_type_counts = {}
        for table in schema_info.tables:
            entity_type = table.entity_type.value
            entity_type_counts[entity_type] = entity_type_counts.get(entity_type, 0) + 1
        
        # Create response
        response = SchemaAnalysisResponse(
            success=True,
            database_name=schema_info.database_name,
            tables_found=len(schema_info.tables),
            entity_types=entity_type_counts,
            relationships_detected=len(schema_info.relationships),
            analysis_time=time.perf_counter() - started,
            analysis_metadata=schema_info.analysis_metadata
        )
        
        # Cache the result
        analyses.add(request.connection.connection_string, StoredAnalysis(schema_info, response))
        
        logger.info(f"Schema analysis completed: {response.tables_found} tables, "
                   f"{response.relationships_detected} relationships")
        
        return response
        
    except Exception as e:
        logger.error(f"Schema analysis failed: {str(e)}")
        
        # Return fallback response for system resilience
        return SchemaAnalysisResponse(
            success=False,
            database_name="unknown",
            tables_found=0,
            entity_types={},
            relationships_detected=0,
            analysis_time=0.0,
            analysis_metadata={
                "error": str(e),
                "fallback_mode": True,
                "recommendation": "Check connection string and database accessibility"
            }
        )

@router.get("/analyze/{database_name}", response_model=SchemaAnalysisResponse)
async def get_cached_analysis(database_name: str):
    """
    Retrieve previously cached schema analysis results.
    
    Use this endpoint to get analysis results without re-analyzing the database.
    """
    
    # Search cache for database name
    cached = analyses.find(database_name)
    if cached:
        logger.info(f"Retrieved cached analysis for {database_name}")
        return cached.response
    
    raise HTTPException(
        status_code=404, 
        detail=f"No cached analysis found for database '{database_name}'. "
               "Run POST /analyze first to analyze the schema."
    )

@router.delete("/analyze/cache")
async def clear_analysis_cache():
    """
    Clear all cached schema analysis results.
    
    Use this endpoint to force fresh analysis on next request.
    """
    cache_size = analyses.clear()
    
    logger.info(f"Cleared {cache_size} cached schema analyses")
    
    return {
        "message": f"Cleared {cache_size} cached analyses",
        "cache_now_empty": True
    }

@router.get("/status")
async def schema_analysis_status():
    """
    Get status of schema analysis system.
    
    Returns information about cached analyses and system health.
    """
    
    cache_info = {
        "cached_analyses": len(analyses),
        "databases_analyzed": analyses.names()
    }
    
    return {
        "status": "operational",
        "feature": "schema_analysis",
        "cache_info": cache_info,
        "capabilities": [
            "PostgreSQL schema analysis",
            "Entity type classification",
            "Relationship detection",
            "Business rule inference",
            "Rapid mode (30 second target)"
        ]
    }
