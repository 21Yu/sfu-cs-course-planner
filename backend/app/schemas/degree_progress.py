from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.schemas.course_responses import CourseSummary


class RequirementProgressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True,
                              alias_generator=to_camel,
                              populate_by_name=True)

    requirement_id: int
    name: str
    status: Literal["met", "planned", "missing"]
    min_courses: int | None = None
    min_credits: int | None = None
    completed_count: int
    planned_count: int
    courses_remaining: int
    completed_credits: int
    planned_credits: int
    credits_remaining: int
    uses_permission_course: bool
    counted_courses: list[CourseSummary]


class PlanProgressResponse(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    plan_id: int
    program_code: str
    requirements: list[RequirementProgressResponse]
