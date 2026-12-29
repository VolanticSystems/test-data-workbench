"""Starting templates for writing a generator by hand."""

from typing import Literal, Optional

from fastapi import APIRouter

from ..models import TeamTemplate, TeamTemplatesResponse
from test_data_workbench.core.template_generator import TeamTemplateGenerator

router = APIRouter()

ENTITY_TYPES = ("user", "customer", "product", "order", "review")


@router.get("/list", response_model=TeamTemplatesResponse)
def get_contribution_templates(
    entity_type: Optional[Literal["user", "customer", "product", "order", "review"]] = None,
    skill_level: Optional[Literal["beginner", "intermediate", "advanced"]] = None,
):
    """Return starting templates, optionally for one entity type or skill level."""
    generator = TeamTemplateGenerator()
    templates = [
        TeamTemplate(
            name=f"{entity}_{level}",
            skill_level=level,
            entity_type=entity,
            description=info["description"],
            template_code=generator.create_generator_template(entity, skill_level=level),
            safe_areas=info["safe_areas"],
        )
        for entity in ENTITY_TYPES if entity_type in (None, entity)
        for level, info in generator.skill_levels.items() if skill_level in (None, level)
    ]
    return TeamTemplatesResponse(
        templates=templates,
        contribution_guide=generator.create_contribution_template("generator", skill_level or "beginner"),
    )
