"""Deployment endpoints: analyze a schema and write generators for it."""

import asyncio
import tempfile
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from ..models import RapidDeploymentRequest, RapidDeploymentResponse
from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
from test_data_workbench.cli.demo import build_demo_database, connection_string_for

router = APIRouter()

MAX_REMEMBERED = 50
_deployments: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_lock = Lock()


def _remember(deployment_id: str, **details: Any) -> None:
    with _lock:
        _deployments.setdefault(deployment_id, {}).update(details)
        while len(_deployments) > MAX_REMEMBERED:
            _deployments.popitem(last=False)


@router.post("/rapid", response_model=RapidDeploymentResponse)
def rapid_deployment(request: RapidDeploymentRequest):
    """
    Analyze a database schema and write generators and supporting files.

    Files go to a new directory below `generated/` where the server runs.
    `target_time` is a reporting threshold, not a limit: a slower run still
    completes, and the response reports `target_achieved` as false.
    """
    deployment_id = uuid.uuid4().hex
    output_directory = f"generated/{deployment_id}"
    _remember(deployment_id, status="running", started_at=time.time(), target_time=request.target_time)

    adapter = RapidAdapter()
    result = asyncio.run(adapter.analyze_and_adapt(
        request.connection.connection_string.get_secret_value(),
        output_directory,
        metadata_only=request.metadata_only,
        schema=request.database_schema,
        timeout=request.connection.timeout,
    ))

    if result.success:
        next_steps = [
            f"Run python generate.py in {output_directory} to produce linked data",
            "Check a generator after editing it with: tdw validate <file>",
        ]
    else:
        next_steps = ["Nothing was generated; see errors"]

    response = RapidDeploymentResponse(
        success=result.success,
        deployment_id=deployment_id,
        completion_time=result.analysis_time,
        target_achieved=result.success and result.analysis_time <= request.target_time,
        phase_times=adapter.phase_times,
        outputs_created={
            "generators": len(result.generated_code),
            "templates": len(result.templates),
            "configs": len(result.config_files),
        },
        next_steps=next_steps,
        output_directory=output_directory if result.success else None,
        errors=result.errors,
        warnings=result.warnings + result.violations,
    )
    _remember(deployment_id, status="completed" if result.success else "failed", result=response)
    return response


@router.get("/rapid/status")
def deployment_status():
    """Counts and timings of the deployments this server remembers."""
    with _lock:
        items = list(_deployments.items())
    finished = [(i, d["result"]) for i, d in items if "result" in d]
    succeeded = [(i, r) for i, r in finished if r.success]
    return {
        "status": "operational",
        "feature": "rapid_deployment",
        "running": sum(d["status"] == "running" for _, d in items),
        "completed": len(succeeded),
        "failed": len(finished) - len(succeeded),
        "recent_completions": [
            {"id": i, "completion_time": r.completion_time, "target_achieved": r.target_achieved}
            for i, r in succeeded[-10:]
        ],
        "average_time": sum(r.completion_time for _, r in succeeded) / len(succeeded) if succeeded else None,
    }


@router.get("/rapid/{deployment_id}")
def get_deployment_status(deployment_id: str):
    """The status and result of one deployment."""
    with _lock:
        details = dict(_deployments.get(deployment_id, {}))
    if not details:
        raise HTTPException(
            status_code=404,
            detail=f"Deployment {deployment_id} not found. The server remembers the last {MAX_REMEMBERED}.")
    return {"deployment_id": deployment_id, **details}


@router.post("/rapid/benchmark")
def benchmark_deployment():
    """Time a deployment of the built-in demo database, in a temporary directory."""
    adapter = RapidAdapter()
    with tempfile.TemporaryDirectory() as work:
        database = Path(work) / "demo.db"
        build_demo_database(database)
        result = asyncio.run(adapter.analyze_and_adapt(
            connection_string_for(database), str(Path(work) / "output")))
    return {
        "benchmark_completed": result.success,
        "completion_time": result.analysis_time,
        "phase_breakdown": adapter.phase_times,
        "outputs_generated": {
            "generators": len(result.generated_code),
            "templates": len(result.templates),
            "configs": len(result.config_files),
        },
        "errors": result.errors,
    }
