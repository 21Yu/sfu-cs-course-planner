from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.course_responses import CourseSummary

from pydantic.alias_generators import to_camel

class ProgramRequirementCourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True,
                              alias_generator=to_camel,
                              populate_by_name=True)

    course: CourseSummary
    group_label: Optional[str] = None
    needs_permission: bool = False

    @field_validator("needs_permission", mode="before")
    @classmethod
    def _unset_means_false(cls, value):
        # A row that hasn't been flushed yet has None until the default applies.
        return bool(value)
