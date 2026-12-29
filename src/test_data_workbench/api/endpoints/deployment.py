"""Deployment endpoints: analyze a schema and write generators for it."""

import asyncio
import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException
from typing import Dict, Any

from ..models import RapidDeploymentRequest, RapidDeploymentResponse
from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
from test_data_workbench.cli.demo import build_demo_database, connection_string_for

router = APIRouter()
logger = logging.getLogger(__name__)

# Track active deployments
active_deployments: Dict[str, Any] = {}

@router.post("/rapid", response_model=RapidDeploymentResponse)
async def rapid_deployment(request: RapidDeploymentRequest):
    """
    Analyze a database schema and write generators, configuration and templates.

    `target_time` is a reporting threshold, not a limit: a slower run still
    completes, and the response reports `target_achieved` as false.
    """
    
    deployment_id = f"deploy_{hash(request.connection.connection_string)}_{int(asyncio.get_event_loop().time())}"
    
    try:
        logger.info(f"Starting rapid deployment {deployment_id}")
        logger.info(f"Target time: {request.target_time} seconds")
        
        # Track deployment
        active_deployments[deployment_id] = {
            "status": "running",
            "start_time": asyncio.get_event_loop().time(),
            "target_time": request.target_time
        }
        
        output_directory = f"generated/{deployment_id}"

        # Create rapid adapter
        adapter = RapidAdapter()
        
        # Execute rapid deployment
        result = await adapter.analyze_and_adapt(
            request.connection.connection_string,
            output_directory
        )
        
        # Calculate performance metrics
        target_achieved = result.success and result.analysis_time <= request.target_time
        phase_times = getattr(adapter, 'phase_times', {})
        
        # Count outputs
        outputs_created = {
            "generators": len(result.generated_code),
            "templates": len(result.templates),
            "configs": len(result.config_files)
        }
        
        # Determine next steps based on success
        if result.success and target_achieved:
            next_steps = [
                "Deployment completed within the target time",
                "Review the generated files in the output directory",
                "Check a generator with: tdw validate <file>",
                "Import a generator class and call generate(count) to produce rows"
            ]
            ready_for_team = True
        elif result.success:
            next_steps = [
                "Deployment completed, slower than the target time",
                "Review the generated files in the output directory",
                "Check a generator with: tdw validate <file>"
            ]
            ready_for_team = True
        else:
            next_steps = [
                "Nothing was generated; see errors",
                "Check the connection string and access to the database"
            ]
            ready_for_team = False
        
        # Create response
        response = RapidDeploymentResponse(
            success=result.success,
            completion_time=result.analysis_time,
            target_achieved=target_achieved,
            phase_times=phase_times,
            outputs_created=outputs_created,
            ready_for_team=ready_for_team,
            next_steps=next_steps,
            output_directory=output_directory if result.success else None,
            errors=result.errors
        )
        
        # Update deployment tracking
        active_deployments[deployment_id]["status"] = "completed" if result.success else "failed"
        active_deployments[deployment_id]["result"] = response
        
        # Forget this deployment after an hour. A timer, not a background task:
        # a task would keep the request open for as long as it waits.
        asyncio.get_running_loop().call_later(3600, active_deployments.pop, deployment_id, None)
        
        # Log results
        logger.info(f"Deployment {deployment_id} {'completed' if result.success else 'failed'} in {result.analysis_time:.1f}s")
        
        return response
        
    except Exception as e:
        logger.error(f"Rapid deployment {deployment_id} failed: {str(e)}")
        
        # Update tracking
        active_deployments[deployment_id]["status"] = "failed"
        active_deployments[deployment_id]["error"] = str(e)
        
        # Return error response
        return RapidDeploymentResponse(
            success=False,
            completion_time=0.0,
            target_achieved=False,
            phase_times={},
            outputs_created={},
            ready_for_team=False,
            next_steps=["Deployment failed; see errors"],
            errors=[str(e)]
        )

@router.get("/rapid/status")
async def deployment_status():
    """
    Get status of all rapid deployments.
    
    Monitor active and recent deployments.
    """
    
    active_count = sum(1 for d in active_deployments.values() if d["status"] == "running")
    completed_count = sum(1 for d in active_deployments.values() if d["status"] == "completed")
    failed_count = sum(1 for d in active_deployments.values() if d["status"] == "failed")
    
    # Get recent completions with timing
    recent_deployments = []
    for dep_id, dep_data in list(active_deployments.items())[-10:]:  # Last 10
        if dep_data["status"] == "completed" and "result" in dep_data:
            result = dep_data["result"]
            recent_deployments.append({
                "id": dep_id,
                "completion_time": result.completion_time,
                "target_achieved": result.target_achieved,
                "success": result.success
            })
    
    return {
        "status": "operational",
        "feature": "rapid_deployment",
        "active_deployments": active_count,
        "completed_today": completed_count,
        "failed_today": failed_count,
        "recent_completions": recent_deployments,
        "performance_stats": {
            "average_time": sum(d["completion_time"] for d in recent_deployments) / max(len(recent_deployments), 1),
            "success_rate": sum(1 for d in recent_deployments if d["success"]) / max(len(recent_deployments), 1),
            "sub_90s_rate": sum(1 for d in recent_deployments if d["target_achieved"]) / max(len(recent_deployments), 1)
        }
    }

@router.get("/rapid/{deployment_id}")
async def get_deployment_status(deployment_id: str):
    """
    Get status of specific deployment.
    
    Track progress of a specific rapid deployment.
    """
    
    if deployment_id not in active_deployments:
        raise HTTPException(
            status_code=404,
            detail=f"Deployment {deployment_id} not found. It may have been cleaned up."
        )
    
    deployment_data = active_deployments[deployment_id]
    
    return {
        "deployment_id": deployment_id,
        "status": deployment_data["status"],
        "start_time": deployment_data["start_time"],
        "target_time": deployment_data["target_time"],
        "result": deployment_data.get("result"),
        "error": deployment_data.get("error")
    }

@router.post("/rapid/benchmark")
async def benchmark_deployment():
    """
    Run deployment benchmark with demo database.
    
    Test the rapid deployment system with a known demo database
    to validate performance and functionality.
    """
    
    logger.info("Starting deployment benchmark")
    
    try:
        adapter = RapidAdapter()
        with tempfile.TemporaryDirectory() as work:
            database = Path(work) / "demo.db"
            build_demo_database(database)
            result = await adapter.analyze_and_adapt(
                connection_string_for(database), str(Path(work) / "output"))
        if not result.success:
            raise RuntimeError("; ".join(result.errors))

        benchmark_result = {
            "benchmark_completed": True,
            "completion_time": result.analysis_time,
            "target_achieved": result.analysis_time <= 90,
            "success": result.success,
            "phase_breakdown": getattr(adapter, 'phase_times', {}),
            "outputs_generated": {
                "generators": len(result.generated_code),
                "templates": len(result.templates),
                "configs": len(result.config_files)
            }
        }
        
        performance_grade = (
            "Excellent" if result.analysis_time <= 60 else
            "Good" if result.analysis_time <= 90 else
            "Needs Optimization"
        )
        
        benchmark_result["performance_grade"] = performance_grade
        
        logger.info(f"Benchmark completed: {performance_grade} ({result.analysis_time:.1f}s)")
        
        return benchmark_result
        
    except Exception as e:
        logger.error(f"Benchmark failed: {str(e)}")
        return {
            "benchmark_completed": False,
            "error": str(e),
            "recommendation": "Check system health and try again"
        }
