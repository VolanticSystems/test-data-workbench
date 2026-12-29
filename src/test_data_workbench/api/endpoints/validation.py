"""Check a generator or scenario before using it."""

from pathlib import PurePath

from fastapi import APIRouter

from ..models import ContributionValidationRequest, ContributionValidationResponse
from test_data_workbench.core.validators import TeamContributionValidator

router = APIRouter()


@router.post("/validate-contribution", response_model=ContributionValidationResponse)
def validate_contribution(request: ContributionValidationRequest):
    """
    Check submitted generator code or a scenario.

    The code is parsed, never run. A valid result means that it has the
    expected structure and none of the blocked imports; it is not a security
    review.
    """
    validator = TeamContributionValidator()
    if request.contribution_type == "generator":
        result = validator.generator_validator.validate_generator_code(
            request.content, PurePath(request.file_path).stem)
    else:
        result = validator.validate_scenario_text(request.content)

    return ContributionValidationResponse(
        valid=result.valid,
        errors=result.errors,
        warnings=result.warnings,
        suggestions=result.suggestions,
    )
