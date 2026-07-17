"""Rapid deployment endpoints - 90-second challenge."""

import logging
import asyncio
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Dict, Any

from ..models import RapidDeploymentRequest, RapidDeploymentResponse
from test_data_workbench.adaptation.rapid_deployment import RapidAdapter

router = APIRouter()
logger = logging.getLogger(__name__)

# Track active deployments
active_deployments: Dict[str, Any] = {}

@router.post("/rapid", response_model=RapidDeploymentResponse)
async def rapid_deployment(request: RapidDeploymentRequest, 
                          background_tasks: BackgroundTasks):
    """
    90-second rapid deployment for day-of-hackathon scenarios.
    
    This endpoint performs complete schema analysis, generator creation,
    and team template generation in under 90 seconds.
    
    **Challenge Mode**: Beat the 90-second target!
    """
    
    deployment_id = f"deploy_{hash(request.connection.connection_string)}_{int(asyncio.get_event_loop().time())}"
    
    try:
        logger.info(f"🚀 Starting rapid deployment {deployment_id}")
        logger.info(f"⏱️  Target time: {request.target_time} seconds")
        
        # Track deployment
        active_deployments[deployment_id] = {
            "status": "running",
            "start_time": asyncio.get_event_loop().time(),
            "target_time": request.target_time
        }
        
        # Create rapid adapter
        adapter = RapidAdapter()
        
        # Execute rapid deployment
        result = await adapter.analyze_and_adapt(
            request.connection.connection_string,
            f"generated/{deployment_id}"
        )
        
        # Calculate performance metrics
        target_achieved = result.analysis_time <= request.target_time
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
                "🎉 Congratulations! Sub-90s deployment achieved",
                "📁 Review generated files in output directory",
                "🧪 Run validation: GET /v4/validation/test-generators",
                "👥 Share templates with your team",
                "🚀 Generate test data: POST /v4/generators/generate"
            ]
            ready_for_team = True
        elif result.success:
            next_steps = [
                "✅ Deployment successful (over time target)",
                "📁 Review generated files",
                "🔧 Consider optimizations for next run",
                "👥 Templates ready for team use"
            ]
            ready_for_team = True
        else:
            next_steps = [
                "🆘 Deployment used emergency fallback",
                "🔍 Check connection string and database access",
                "📋 Review error logs",
                "🔄 Retry with different parameters"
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
            next_steps=next_steps
        )
        
        # Update deployment tracking
        active_deployments[deployment_id]["status"] = "completed"
        active_deployments[deployment_id]["result"] = response
        
        # Schedule cleanup
        background_tasks.add_task(cleanup_deployment, deployment_id)
        
        # Log results
        status_emoji = "🏆" if target_achieved else "⚠️" if result.success else "❌"
        logger.info(f"{status_emoji} Deployment {deployment_id} completed in {result.analysis_time:.1f}s")
        
        return response
        
    except Exception as e:
        logger.error(f"❌ Rapid deployment {deployment_id} failed: {str(e)}")
        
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
            next_steps=[
                "❌ Deployment failed with error",
                "🔍 Check logs for error details", 
                "🔧 Verify connection parameters",
                "🔄 Try again or contact support"
            ]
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
    
    logger.info("🏁 Starting deployment benchmark")
    
    # Use demo connection string (would be configured)
    demo_request = RapidDeploymentRequest(
        connection={
            "connection_string": "demo://benchmark_database",
            "timeout": 30
        },
        output_preference="standard",
        target_time=90
    )
    
    # Run benchmark
    try:
        adapter = RapidAdapter()
        result = await adapter.analyze_and_adapt(
            "demo://benchmark",
            "benchmark_output"
        )
        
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
            "🏆 Excellent" if result.analysis_time <= 60 else
            "🥈 Good" if result.analysis_time <= 90 else
            "🥉 Needs Optimization"
        )
        
        benchmark_result["performance_grade"] = performance_grade
        
        logger.info(f"🏁 Benchmark completed: {performance_grade} ({result.analysis_time:.1f}s)")
        
        return benchmark_result
        
    except Exception as e:
        logger.error(f"❌ Benchmark failed: {str(e)}")
        return {
            "benchmark_completed": False,
            "error": str(e),
            "recommendation": "Check system health and try again"
        }

async def cleanup_deployment(deployment_id: str):
    """Background task to clean up old deployment data."""
    # Wait 1 hour before cleanup
    await asyncio.sleep(3600)
    
    if deployment_id in active_deployments:
        del active_deployments[deployment_id]
        logger.info(f"Cleaned up deployment {deployment_id}")