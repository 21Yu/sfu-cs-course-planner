"""Program endpoints: the requirements a program is made of."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ProgramRequirement
from app.schemas.course_responses import ErrorResponse
from app.schemas.program_requirements import ProgramRequirementResponse
from app.services.degree_progress import get_requirements

router = APIRouter(prefix="/api/programs", tags=["programs"])


@router.get(
    "/{program_code}/requirements",
    response_model=list[ProgramRequirementResponse],
    responses={404: {"model": ErrorResponse}},
    summary="List a program's requirements",
)
def list_program_requirements(
    program_code: str,
    db: Session = Depends(get_db),
) -> list[ProgramRequirement]:
    requirements = get_requirements(db, program_code)
    if not requirements:
        raise HTTPException(status_code=404, detail="Program not found")
    return requirements
