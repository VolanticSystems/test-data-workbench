"""FastAPI main application for V4 Team Coordination."""

import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from .models import *
from .endpoints import (
    schema_router, generator_router, template_router,
    validation_router, deployment_router, team_router
)

# Global state for tracking system health
startup_time = time.time()
request_count = 0

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle."""
    # Startup
    logging.info("🚀 V4 Adaptive Framework API starting up")
    
    # Initialize core systems
    from test_data_workbench.core.feature_flags import FeatureFlags
    from test_data_workbench.core.defensive_manager import DefensiveGeneratorManager
    
    app.state.feature_flags = FeatureFlags()
    app.state.defensive_manager = DefensiveGeneratorManager(app.state.feature_flags)
    
    logging.info("✅ Core systems initialized")
    yield
    
    # Shutdown
    logging.info("🛑 V4 Adaptive Framework API shutting down")

# Create FastAPI app
app = FastAPI(
    title="V4 Adaptive Framework API",
    description="Team-Resilient Schema Analysis and Generator Creation System",
    version="4.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware for team collaboration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8080"],  # Add your frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request tracking middleware
@app.middleware("http")
async def track_requests(request, call_next):
    """Track request metrics for system health."""
    global request_count
    request_count += 1
    
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    
    # Add timing header
    response.headers["X-Process-Time"] = str(process_time)
    return response

# Include routers
app.include_router(schema_router, prefix="/v4/schema", tags=["Schema Analysis"])
app.include_router(generator_router, prefix="/v4/generators", tags=["Generator Creation"])
app.include_router(template_router, prefix="/v4/templates", tags=["Team Templates"])
app.include_router(validation_router, prefix="/v4/validation", tags=["Quality Gates"])
app.include_router(deployment_router, prefix="/v4/deployment", tags=["Rapid Deployment"])
app.include_router(team_router, prefix="/v4/team", tags=["Team Coordination"])

# Root endpoint
@app.get("/", response_model=dict)
async def root():
    """Welcome message and system overview."""
    uptime = time.time() - startup_time
    
    return {
        "message": "V4 Adaptive Framework - Team-Resilient Schema Analysis System",
        "version": "4.0.0",
        "status": "operational",
        "uptime_seconds": round(uptime, 2),
        "requests_served": request_count,
        "capabilities": [
            "90-second schema analysis",
            "Auto-generator creation",
            "Team-safe templates",
            "Defensive fallbacks",
            "Quality validation"
        ],
        "endpoints": {
            "schema_analysis": "/v4/schema/analyze",
            "rapid_deployment": "/v4/deployment/rapid",
            "team_templates": "/v4/templates/list",
            "health_check": "/health",
            "documentation": "/docs"
        }
    }

# Health check endpoint
@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Comprehensive health check for system monitoring."""
    uptime = time.time() - startup_time
    
    # Check feature flags
    feature_flags = getattr(app.state, 'feature_flags', None)
    enabled_features = list(feature_flags.enabled_features) if feature_flags else []
    
    # Check defensive manager
    defensive_manager = getattr(app.state, 'defensive_manager', None)
    health_report = defensive_manager.get_health_report() if defensive_manager else {}
    
    return HealthCheckResponse(
        status="healthy",
        version="4.0.0",
        uptime=uptime,
        features_enabled=enabled_features,
        system_info={
            "requests_served": request_count,
            "registered_generators": health_report.get("registered_generators", 0),
            "error_counts": health_report.get("error_counts", {}),
            "performance_averages": health_report.get("performance_averages", {})
        }
    )

# Team status endpoint
@app.get("/v4/team/status", response_model=TeamStatusResponse)
async def team_status():
    """Get real-time team collaboration status."""
    feature_flags = getattr(app.state, 'feature_flags', None)
    flag_status = {}
    if feature_flags:
        for flag in feature_flags.enabled_features:
            flag_status[flag] = True
        for flag in feature_flags.disabled_features:
            flag_status[flag] = False
    
    return TeamStatusResponse(
        active_contributors=0,  # Would be tracked in real implementation
        contributions_today=0,
        validation_queue=0,
        feature_flags=flag_status,
        system_health="excellent",
        recent_activity=[]
    )

# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    """Custom 404 handler with helpful information."""
    return JSONResponse(
        status_code=404,
        content={
            "error": "Endpoint not found",
            "message": f"The endpoint {request.url.path} does not exist",
            "available_endpoints": [
                "/v4/schema/analyze - Analyze database schema",
                "/v4/deployment/rapid - 90-second deployment",
                "/v4/templates/list - Get team templates",
                "/health - System health check",
                "/docs - API documentation"
            ],
            "suggestion": "Check the API documentation at /docs for available endpoints"
        }
    )

@app.exception_handler(500)
async def internal_error_handler(request, exc):
    """Custom 500 handler with safe error reporting."""
    logging.error(f"Internal error on {request.url.path}: {exc}")
    
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred. The system has fallbacks enabled.",
            "recovery_action": "The system will automatically attempt recovery",
            "support": "Check system health at /health or contact team lead",
            "incident_id": f"inc_{int(time.time())}"
        }
    )

# Development server runner
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Run V4 Adaptive Framework API")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to") 
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    parser.add_argument("--log-level", default="info", help="Log level")
    
    args = parser.parse_args()
    
    print("🚀 Starting V4 Adaptive Framework API")
    print(f"📡 Server: http://{args.host}:{args.port}")
    print(f"📚 Docs: http://{args.host}:{args.port}/docs")
    print("🔄 Ready for team collaboration!")
    
    uvicorn.run(
        "api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level=args.log_level
    )