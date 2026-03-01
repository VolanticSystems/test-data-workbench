"""Team template endpoints."""

import logging
from fastapi import APIRouter
from ..models import TeamTemplatesResponse, TeamTemplate

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("/list", response_model=TeamTemplatesResponse)
async def get_contribution_templates():
    """Return templates for team members to safely add features."""
    
    templates = [
        TeamTemplate(
            name="User Generator - Beginner",
            skill_level="beginner",
            entity_type="user",
            description="Safe template for generating user data",
            template_code="# Basic user generator template",
            safe_areas=["generate_record method", "field customization"],
            avoid_areas=["core validation", "schema analysis"]
        )
    ]
    
    return TeamTemplatesResponse(
        templates=templates,
        contribution_guide="# Team Contribution Guide\nWelcome to the team!",
        readme_content="# Project README\nGenerated test data framework"
    )