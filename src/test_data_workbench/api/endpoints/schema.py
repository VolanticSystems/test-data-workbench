"""Schema analysis endpoints."""

import logging
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Dict, Any

from ..models import SchemaAnalysisRequest, SchemaAnalysisResponse
from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory cache for demo purposes (use Redis in production)
analysis_cache: Dict[str, Any] = {}

@router.post("/analyze", response_model=SchemaAnalysisResponse)
async def analyze_production_schema(request: SchemaAnalysisRequest, 
                                   background_tasks: BackgroundTasks):
    """
    Analyze unknown database schema and return generator strategy.
    
    This endpoint performs rapid schema analysis to understand the structure
    of an unknown production database for test data generation.
    """
    
    try:
        logger.info(f"Starting schema analysis for database")
        
        # Check cache first
        cache_key = hash(request.connection.connection_string)
        if cache_key in analysis_cache:
            logger.info("Returning cached schema analysis")
            return analysis_cache[cache_key]
        
        # Perform analysis
        analyzer = SchemaAnalyzer()
        schema_info = await analyzer.analyze_production_schema(
            request.connection.connection_string
        )
        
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
            analysis_time=schema_info.analysis_metadata.get('analysis_time', 0.0),
            analysis_metadata=schema_info.analysis_metadata
        )
        
        # Cache the result
        analysis_cache[cache_key] = response
        
        # Schedule cache cleanup in background
        background_tasks.add_task(cleanup_old_cache_entries)
        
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
    for cached_response in analysis_cache.values():
        if cached_response.database_name == database_name:
            logger.info(f"Retrieved cached analysis for {database_name}")
            return cached_response
    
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
    global analysis_cache
    cache_size = len(analysis_cache)
    analysis_cache.clear()
    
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
        "cached_analyses": len(analysis_cache),
        "databases_analyzed": list(set(
            response.database_name for response in analysis_cache.values()
            if response.success
        ))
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

async def cleanup_old_cache_entries():
    """Background task to prevent cache from growing too large."""
    global analysis_cache
    
    # Keep only the most recent 50 analyses
    if len(analysis_cache) > 50:
        # Remove oldest entries (simple FIFO for demo)
        items_to_remove = len(analysis_cache) - 50
        keys_to_remove = list(analysis_cache.keys())[:items_to_remove]
        
        for key in keys_to_remove:
            del analysis_cache[key]
        
        logger.info(f"Cache cleanup: removed {items_to_remove} old entries")