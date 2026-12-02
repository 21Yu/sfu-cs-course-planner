"""Compare a student's courses with a program's requirements.

Each requirement is counted in *groups*. Courses that share a ``group_label`` are
alternatives, so a group counts once no matter how many of its courses were taken.
A course with no label is its own group. A requirement is satisfied when the
groups counted reach ``min_courses`` and/or the credits of those groups reach
``min_credits`` (whichever are set; if neither is set, one group is enough).

Status of a requirement:

* ``met``: completed courses alone satisfy it
* ``planned``: it is satisfied once the planned courses are added
* ``missing``: it is not satisfied even with the planned courses
"""

from dataclasses import dataclass, field
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Course, Plan, ProgramRequirement, ProgramRequirementCourse

MET = "met"
PLANNED = "planned"
MISSING = "missing"


@dataclass
class RequirementProgress:
    requirement: ProgramRequirement
    status: str
    completed_count: int = 0
    planned_count: int = 0          # additional groups the plan adds on top of completed
    completed_credits: int = 0
    planned_credits: int = 0        # additional credits the plan adds on top of completed
    uses_permission_course: bool = False
    counted_courses: list[Course] = field(default_factory=list)

    @property
    def courses_remaining(self) -> int:
        needed = self.requirement.min_courses or 0
        return max(0, needed - self.completed_count - self.planned_count)

    @property
    def credits_remaining(self) -> int:
        needed = self.requirement.min_credits or 0
        return max(0, needed - self.completed_credits - self.planned_credits)


def _is_satisfied(requirement: ProgramRequirement, count: int, credits: int) -> bool:
    if requirement.min_courses is None and requirement.min_credits is None:
        return count >= 1
    if requirement.min_courses is not None and count < requirement.min_courses:
        return False
    if requirement.min_credits is not None and credits < requirement.min_credits:
        return False
    return True


def _count_groups(
    links: Iterable[ProgramRequirementCourse], taken: set[int]
) -> tuple[int, int, list[ProgramRequirementCourse]]:
    """Groups with at least one taken course, their credits, and the course counted for each."""
    best: dict[str, ProgramRequirementCourse] = {}
    for link in links:
        if link.course_id not in taken:
            continue
        key = link.group_label if link.group_label is not None else f"course:{link.course_id}"
        current = best.get(key)
        # Within a group, prefer a course that needs no permission.
        if current is None or (current.needs_permission and not link.needs_permission):
            best[key] = link
    counted = list(best.values())
    return len(counted), sum(link.course.credits for link in counted), counted


def requirement_progress(
    requirement: ProgramRequirement,
    completed_ids: set[int],
    planned_ids: set[int],
) -> RequirementProgress:
    completed_count, completed_credits, _ = _count_groups(requirement.courses, completed_ids)
    total_count, total_credits, counted = _count_groups(
        requirement.courses, completed_ids | planned_ids
    )

    if _is_satisfied(requirement, completed_count, completed_credits):
        status = MET
    elif _is_satisfied(requirement, total_count, total_credits):
        status = PLANNED
    else:
        status = MISSING

    return RequirementProgress(
        requirement=requirement,
        status=status,
        completed_count=completed_count,
        planned_count=total_count - completed_count,
        completed_credits=completed_credits,
        planned_credits=total_credits - completed_credits,
        uses_permission_course=any(link.needs_permission for link in counted),
        counted_courses=[link.course for link in counted],
    )


def normalize_program_code(code: str) -> str:
    """'cmpt-major' and 'CMPT_MAJOR' are the same program."""
    return code.strip().upper().replace("-", "_")


def get_requirements(db: Session, program_code: str) -> list[ProgramRequirement]:
    return list(db.scalars(
        select(ProgramRequirement)
        .options(
            selectinload(ProgramRequirement.courses).selectinload(ProgramRequirementCourse.course)
        )
        .where(ProgramRequirement.program_code == normalize_program_code(program_code))
        .order_by(ProgramRequirement.id)
    ))


def get_plan_progress(
    db: Session,
    plan: Plan,
    program_code: str,
    completed_ids: Iterable[int] = (),
) -> list[RequirementProgress] | None:
    """Progress of ``plan`` against every requirement of the program.

    ``completed_ids`` are the IDs of courses the student has already finished. Every
    other course in the plan counts as planned. Returns None if the program has no
    requirements.
    """
    requirements = get_requirements(db, program_code)
    if not requirements:
        return None

    completed = set(completed_ids)
    planned = {pc.course_id for pc in plan.plan_courses} - completed
    return [requirement_progress(r, completed, planned) for r in requirements]
