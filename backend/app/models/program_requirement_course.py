from typing import Optional

from sqlalchemy import Boolean, ForeignKey, String, false
from sqlalchemy.orm import mapped_column, Mapped, relationship

from app.models.base import Base

class ProgramRequirementCourse(Base):
    __tablename__ = "program_requirement_courses"

    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("program_requirements.id"),
        primary_key=True
    )

    program_requirement: Mapped["ProgramRequirement"] = relationship(
        back_populates="courses"
    )

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id"),
        primary_key=True
    )

    course: Mapped["Course"] = relationship()

    # Courses in the same requirement with the same label are alternatives, so
    # only one of them counts (e.g. MATH 150 / MATH 151). NULL means the course
    # is its own group.
    group_label: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True
    )

    # Substitutes the School has to approve, like MATH 154 for MATH 150.
    needs_permission: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False
    )
