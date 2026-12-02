"""Load degree requirements from a JSON file into program_requirements.

Each entry in the JSON's ``requirements`` list becomes one ``ProgramRequirement``
row. Its courses become ``ProgramRequirementCourse`` rows. An entry lists its
courses in one of two ways:

* ``courses``: a list. A plain string is one course. A nested list is a set of
  alternatives that share a group, so only one of them counts. A dict
  ``{"code": ..., "permission": true}`` is a course the School has to approve.
* ``from_table_I_columns``: every course in those columns of Table I (or
  ``"all"`` for every column), optionally limited by ``min_level``, plus Table III
  (``include_table_III``) and the permission courses (``include_permission_courses``).
  With ``group_by_column`` each column is its own group.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Course, ProgramRequirement, ProgramRequirementCourse


@dataclass
class RequirementCourse:
    code: str
    group_label: str | None = None
    needs_permission: bool = False


@dataclass
class LoadStats:
    program_code: str = ""
    requirements: int = 0
    links: int = 0
    missing_courses: list[str] = field(default_factory=list)


def course_level(code: str) -> int:
    """'CMPT 105W' -> 105. Returns 0 if the code has no number."""
    match = re.search(r"\d+", code.split(" ", 1)[-1])
    return int(match.group()) if match else 0


def _from_entry(item) -> tuple[str, bool]:
    if isinstance(item, dict):
        return item["code"], bool(item.get("permission", False))
    return item, False


def _explicit_courses(items: list) -> list[RequirementCourse]:
    courses = []
    for item in items:
        if isinstance(item, list):
            codes = [_from_entry(alt) for alt in item]
            label = "/".join(code for code, _ in codes)
            courses.extend(RequirementCourse(code, label, perm) for code, perm in codes)
        else:
            code, perm = _from_entry(item)
            courses.append(RequirementCourse(code, None, perm))
    return courses


def _table_courses(entry: dict, tables: dict) -> list[RequirementCourse]:
    table_one: dict[str, list[str]] = tables["I"]
    columns = entry["from_table_I_columns"]
    if columns == "all":
        columns = list(table_one)
    min_level = entry.get("min_level", 0)
    by_column = entry.get("group_by_column", False)

    courses = []
    for column in columns:
        for code in table_one[column]:
            if course_level(code) >= min_level:
                courses.append(RequirementCourse(code, column if by_column else None))

    if entry.get("include_table_III"):
        courses.extend(
            RequirementCourse(code) for code in tables.get("III", [])
            if course_level(code) >= min_level
        )
    if entry.get("include_permission_courses"):
        courses.extend(
            RequirementCourse(code, needs_permission=True)
            for code in tables.get("permission_I_or_III", [])
            if course_level(code) >= min_level
        )
    return courses


def expand_requirement(entry: dict, tables: dict) -> list[RequirementCourse]:
    """Turn one JSON requirement into a de-duplicated list of courses."""
    if "from_table_I_columns" in entry:
        courses = _table_courses(entry, tables)
    else:
        courses = _explicit_courses(entry["courses"])

    unique: dict[str, RequirementCourse] = {}
    for course in courses:
        seen = unique.get(course.code)
        # A course listed twice keeps the version that needs no permission.
        if seen is None or (seen.needs_permission and not course.needs_permission):
            unique[course.code] = course
    return list(unique.values())


def load_requirements(db: Session, data: dict) -> LoadStats:
    """Replace the stored requirements for ``data["program_code"]`` with ``data``.

    Safe to run again: the program's old rows are removed first. Course codes that
    are not in the courses table are skipped and reported in ``missing_courses``.
    """
    program_code = data["program_code"]
    stats = LoadStats(program_code=program_code)

    old_ids = list(db.scalars(
        select(ProgramRequirement.id).where(ProgramRequirement.program_code == program_code)
    ))
    if old_ids:
        db.execute(delete(ProgramRequirementCourse).where(
            ProgramRequirementCourse.requirement_id.in_(old_ids)))
        db.execute(delete(ProgramRequirement).where(ProgramRequirement.id.in_(old_ids)))

    course_ids = dict(db.execute(select(Course.course_code, Course.id)).all())
    missing: set[str] = set()

    for entry in data["requirements"]:
        requirement = ProgramRequirement(
            program_code=program_code,
            name=entry["name"],
            min_courses=entry.get("min_courses"),
            min_credits=entry.get("min_credits"),
        )
        for course in expand_requirement(entry, data.get("tables", {})):
            course_id = course_ids.get(course.code)
            if course_id is None:
                missing.add(course.code)
                continue
            requirement.courses.append(ProgramRequirementCourse(
                course_id=course_id,
                group_label=course.group_label,
                needs_permission=course.needs_permission,
            ))
        db.add(requirement)
        stats.requirements += 1
        stats.links += len(requirement.courses)

    db.commit()
    stats.missing_courses = sorted(missing)
    return stats


def load_requirements_file(db: Session, path: Path) -> LoadStats:
    with path.open(encoding="utf-8") as f:
        return load_requirements(db, json.load(f))
