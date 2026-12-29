"""FastAPI application for Test Data Workbench.

The API has no authentication. It connects to databases and writes files for
whoever can reach it, so it is meant for the machine it runs on. It answers
only requests addressed to this machine, which also keeps web pages from
reaching it through a host name that points here.
"""

import argparse
import ipaddress
import logging
import os
import time
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from test_data_workbench import __version__
from test_data_workbench.core.defensive_manager import DefensiveGeneratorManager
from test_data_workbench.core.feature_flags import FeatureFlags

from .endpoints import (
    deployment_router, generator_router, schema_router, template_router, validation_router,
)
from .models import HealthCheckResponse

logger = logging.getLogger(__name__)
startup_time = time.time()
request_count = 0

# Other host names the server may be addressed by, separated by commas.
_extra_hosts = [host.strip() for host in os.environ.get("TDW_ALLOWED_HOSTS", "").split(",") if host.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.feature_flags = FeatureFlags()
    app.state.defensive_manager = DefensiveGeneratorManager(app.state.feature_flags)
    yield


app = FastAPI(
    title="Test Data Workbench API",
    description="Analyzes a database schema and generates Python test data generators for it.",
    version=__version__,
    lifespan=lifespan,
)

ALLOWED_ORIGINS = ["http://localhost:3000", "http://localhost:8080"]
MAX_BODY = 5_000_000

# Browser front ends running on this machine.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[
    "127.0.0.1", "localhost",
    # The IPv6 form of localhost. Older versions of Starlette cut the host at its
    # first colon, which leaves "[" for any IPv6 address. That is safe too: an
    # address, unlike a name, cannot be pointed here by someone else.
    "[::1]", "::1", "[", *_extra_hosts])


@app.middleware("http")
async def refuse_unwanted(request, call_next):
    """Stop web pages elsewhere from sending requests here, and oversized bodies."""
    origin = request.headers.get("origin")
    own = f"{request.url.scheme}://{request.headers.get('host', '')}"
    if origin and origin not in (*ALLOWED_ORIGINS, own):
        return JSONResponse(status_code=403, content={"error": "Requests from this origin are not accepted"})
    length = request.headers.get("content-length", "0")
    if "transfer-encoding" in request.headers or not length.isdigit() or int(length) > MAX_BODY:
        return JSONResponse(status_code=413, content={"error": f"Send at most {MAX_BODY} bytes, with a length"})
    return await call_next(request)


@app.middleware("http")
async def track_requests(request, call_next):
    """Count requests and report how long each took."""
    global request_count
    request_count += 1
    started = time.time()
    response = await call_next(request)
    response.headers["X-Process-Time"] = str(time.time() - started)
    return response


app.include_router(schema_router, prefix="/v4/schema", tags=["Schema Analysis"])
app.include_router(generator_router, prefix="/v4/generators", tags=["Generator Creation"])
app.include_router(template_router, prefix="/v4/templates", tags=["Templates"])
app.include_router(validation_router, prefix="/v4/validation", tags=["Quality Gates"])
app.include_router(deployment_router, prefix="/v4/deployment", tags=["Rapid Deployment"])


@app.get("/", response_model=dict)
async def root():
    """What this server is, and where its main endpoints are."""
    return {
        "message": "Test Data Workbench API",
        "version": __version__,
        "status": "operational",
        "uptime_seconds": round(time.time() - startup_time, 2),
        "requests_served": request_count,
        "capabilities": [
            "Schema analysis",
            "Generator creation",
            "Test data generation",
            "Generator validation",
            "Starting templates",
        ],
        "endpoints": {
            "schema_analysis": "/v4/schema/analyze",
            "rapid_deployment": "/v4/deployment/rapid",
            "create_generators": "/v4/generators/create",
            "generate_data": "/v4/generators/generate",
            "validate_generator": "/v4/validation/validate-contribution",
            "templates": "/v4/templates/list",
            "health_check": "/health",
            "documentation": "/docs",
        },
    }


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Whether the server is up, for monitoring."""
    flags = getattr(app.state, "feature_flags", None)
    manager = getattr(app.state, "defensive_manager", None)
    report = manager.get_health_report() if manager else {}
    return HealthCheckResponse(
        status="healthy",
        version=__version__,
        uptime=time.time() - startup_time,
        features_enabled=sorted(flags.enabled_features) if flags else [],
        system_info={
            "requests_served": request_count,
            "registered_generators": report.get("registered_generators", 0),
            "error_counts": report.get("error_counts", {}),
            "performance_averages": report.get("performance_averages", {}),
        },
    )


@app.exception_handler(404)
async def not_found_handler(request, exc):
    """Pass on an endpoint's own explanation; otherwise list the endpoints."""
    detail = getattr(exc, "detail", None)
    if detail and detail != "Not Found":
        return JSONResponse(status_code=404, content={"error": "Not found", "message": detail})
    return JSONResponse(
        status_code=404,
        content={
            "error": "Endpoint not found",
            "message": f"The endpoint {request.url.path} does not exist",
            "available_endpoints": sorted(
                path for path in app.openapi()["paths"] if path.startswith("/v4/") or path == "/health"),
            "suggestion": "See /docs for all endpoints",
        },
    )


@app.exception_handler(RequestValidationError)
async def invalid_request_handler(request, exc):
    """The standard response without the submitted values, which may include a password."""
    return JSONResponse(status_code=422, content={"detail": [
        {"type": error["type"], "loc": list(error["loc"]), "msg": error["msg"]} for error in exc.errors()
    ]})


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    logger.error("Internal error on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred. Details are in the server log.",
        },
    )


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def main(argv=None) -> int:
    """Development server."""
    parser = argparse.ArgumentParser(description="Run Test Data Workbench API")
    parser.add_argument("--host", default="127.0.0.1", help="Address to listen on")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    parser.add_argument("--reload", action="store_true", help="Restart when the code changes")
    parser.add_argument("--log-level", default="info", help="Log level")
    parser.add_argument("--allow-remote", action="store_true",
                        help="Permit an address that other machines can reach. There is no authentication")
    args = parser.parse_args(argv)

    if not _is_local(args.host) and not args.allow_remote:
        parser.error(
            f"{args.host} can be reached from other machines, and this API has no authentication. "
            "Add --allow-remote if that is intended, and set TDW_ALLOWED_HOSTS to the names it may be reached by.")

    print(f"Test Data Workbench API on http://{args.host}:{args.port} (documentation: /docs)")
    uvicorn.run(
        "test_data_workbench.api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level=args.log_level,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
