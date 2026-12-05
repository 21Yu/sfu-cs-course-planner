import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.load_requirements import DEFAULT_FILE
from app.models import Course, Plan, PlanCourse, ProgramRequirement, ProgramRequirementCourse
from app.services.degree_progress import (
    MET,
    MISSING,
    PLANNED,
    get_plan_progress,
    requirement_progress,
)
from app.services.requirements_import import (
    course_level,
    expand_requirement,
    load_requirements,
    load_requirements_file,
)

PASSWORD = "correct horse battery"


# ---------- Helpers ----------

def all_codes(data) -> set[str]:
    """Every course code that appears anywhere in the requirements JSON."""
    return set(re.findall(r'"((?:[A-Z]{3,4}) \d{3}[A-Z]?)"', json.dumps(data)))


def add_course(db, code, credits=3):
    dept, number = code.split(" ")
    course = Course(title=code, course_code=code, credits=credits, dept=dept, number=number)
    db.add(course)
    db.flush()
    return course


def seed_courses(db, codes, credits=3):
    return {code: add_course(db, code, credits) for code in sorted(codes)}


@pytest.fixture
def data():
    return json.loads(Path(DEFAULT_FILE).read_text(encoding="utf-8"))


@pytest.fixture
def loaded(db, data):
    courses = seed_courses(db, all_codes(data))
    stats = load_requirements(db, data)
    requirements = {r.id: r for r in db.scalars(select(ProgramRequirement))}
    return courses, stats, list(requirements.values())


def by_name(requirements, name, nth=0):
    return [r for r in requirements if r.name == name][nth]


# ---------- Loader ----------

def test_course_level():
    assert course_level("CMPT 105W") == 105
    assert course_level("MACM 401") == 401


def test_loads_one_row_per_requirement(loaded, data):
    _, stats, requirements = loaded

    assert stats.requirements == len(data["requirements"]) == 7
    assert stats.missing_courses == []
    assert {r.program_code for r in requirements} == {"CMPT_MAJOR"}
    assert [r.name for r in sorted(requirements, key=lambda r: r.id)] == [
        "Lower Division", "Writing", "BSc", "Breadth", "Breadth", "Depth", "BSc",
    ]


def test_lower_division_groups_alternatives(loaded):
    _, _, requirements = loaded
    lower = by_name(requirements, "Lower Division")

    labels = {}
    for link in lower.courses:
        labels.setdefault(link.group_label, []).append(link.course.course_code)

    assert lower.min_courses == 13
    assert sorted(labels["MATH 150/MATH 151/MATH 154/MATH 157"]) == [
        "MATH 150", "MATH 151", "MATH 154", "MATH 157"]
    assert sorted(labels["MATH 232/MATH 240"]) == ["MATH 232", "MATH 240"]
    # 13 groups: 10 stand-alone courses plus 3 alternative groups.
    assert len(labels[None]) == 10
    assert len({link.group_label or link.course_id for link in lower.courses}) == 13


def test_permission_substitutes_are_flagged(loaded):
    _, _, requirements = loaded
    lower = by_name(requirements, "Lower Division")
    flagged = {l.course.course_code for l in lower.courses if l.needs_permission}

    assert flagged == {"MATH 154", "MATH 157", "MATH 155", "MATH 158"}


def test_required_courses_are_single_rows(loaded):
    _, _, requirements = loaded

    assert [l.course.course_code for l in by_name(requirements, "Writing").courses] == ["CMPT 376W"]
    assert [l.course.course_code for l in by_name(requirements, "BSc", 0).courses] == ["MACM 316"]
    assert [l.course.course_code for l in by_name(requirements, "Breadth", 0).courses] == ["CMPT 307"]


def test_breadth_is_grouped_by_column_and_skips_theory(loaded, data):
    _, _, requirements = loaded
    breadth = by_name(requirements, "Breadth", 1)

    columns = {l.group_label for l in breadth.courses}
    assert breadth.min_courses == 4
    assert columns == set(data["tables"]["I"]) - {"Theoretical Computing Science"}
    assert not any(l.needs_permission for l in breadth.courses)


def test_depth_is_only_400_level(loaded):
    _, _, requirements = loaded
    depth = by_name(requirements, "Depth")

    assert depth.min_courses == 4
    assert all(course_level(l.course.course_code) >= 400 for l in depth.courses)
    # Permission courses are included and flagged.
    assert {l.course.course_code for l in depth.courses if l.needs_permission} == {
        "CMPT 415", "CMPT 416", "CMPT 496", "CMPT 497", "CMPT 498"}


def test_last_bsc_row_has_table_one_and_three(loaded, data):
    _, _, requirements = loaded
    bsc = by_name(requirements, "BSc", 1)
    codes = {l.course.course_code for l in bsc.courses}

    assert bsc.min_courses == 2
    assert "MACM 401" in codes          # Table III
    assert "CMPT 310" in codes          # Table I
    assert "CMPT 318" in codes          # permission course below 400 level
    assert all(l.group_label is None for l in bsc.courses)


def test_loading_twice_does_not_duplicate(db, data):
    seed_courses(db, all_codes(data))

    first = load_requirements(db, data)
    second = load_requirements(db, data)

    assert db.query(ProgramRequirement).count() == 7
    assert second.links == first.links


def test_missing_courses_are_reported_not_fatal(db, data):
    seed_courses(db, all_codes(data) - {"MATH 152"})

    stats = load_requirements(db, data)

    assert stats.missing_courses == ["MATH 152"]
    assert stats.requirements == 7


def test_load_requirements_file(db):
    seed_courses(db, all_codes(json.loads(Path(DEFAULT_FILE).read_text(encoding="utf-8"))))

    stats = load_requirements_file(db, Path(DEFAULT_FILE))

    assert stats.program_code == "CMPT_MAJOR"


def test_expand_dedupes_and_prefers_no_permission():
    entry = {"name": "x", "courses": ["CMPT 120", {"code": "CMPT 120", "permission": True}]}

    courses = expand_requirement(entry, {})

    assert [(c.code, c.needs_permission) for c in courses] == [("CMPT 120", False)]


# ---------- Engine ----------

def ids(courses, *codes):
    return {courses[c].id for c in codes}


def test_alternatives_count_once(loaded):
    courses, _, requirements = loaded
    lower = by_name(requirements, "Lower Division")

    progress = requirement_progress(lower, ids(courses, "MATH 150", "MATH 151"), set())

    assert progress.completed_count == 1


def test_single_required_course_status(loaded):
    courses, _, requirements = loaded
    writing = by_name(requirements, "Writing")

    assert requirement_progress(writing, set(), set()).status == MISSING
    assert requirement_progress(writing, set(), ids(courses, "CMPT 376W")).status == PLANNED
    assert requirement_progress(writing, ids(courses, "CMPT 376W"), set()).status == MET


def test_breadth_needs_four_different_columns(loaded):
    courses, _, requirements = loaded
    breadth = by_name(requirements, "Breadth", 1)

    two_in_one_column = ids(courses, "CMPT 310", "CMPT 340", "CMPT 361")
    assert requirement_progress(breadth, set(), two_in_one_column).planned_count == 2

    four_columns = ids(courses, "CMPT 310", "CMPT 361", "CMPT 303", "CMPT 353")
    progress = requirement_progress(breadth, set(), four_columns)
    assert progress.status == PLANNED
    assert progress.courses_remaining == 0


def test_theory_column_does_not_count_for_breadth(loaded):
    courses, _, requirements = loaded
    breadth = by_name(requirements, "Breadth", 1)

    progress = requirement_progress(breadth, set(), ids(courses, "CMPT 308", "CMPT 404"))

    assert progress.planned_count == 0


def test_permission_substitute_is_flagged(loaded):
    courses, _, requirements = loaded
    lower = by_name(requirements, "Lower Division")

    progress = requirement_progress(lower, set(), ids(courses, "MATH 154"))

    assert progress.planned_count == 1
    assert progress.uses_permission_course is True


def test_regular_course_preferred_over_permission_in_group(loaded):
    courses, _, requirements = loaded
    lower = by_name(requirements, "Lower Division")

    progress = requirement_progress(lower, set(), ids(courses, "MATH 154", "MATH 150"))

    assert progress.uses_permission_course is False


def test_completed_and_planned_are_split(loaded):
    courses, _, requirements = loaded
    depth = by_name(requirements, "Depth")

    progress = requirement_progress(
        depth, ids(courses, "CMPT 410"), ids(courses, "CMPT 413", "CMPT 431"))

    assert (progress.completed_count, progress.planned_count) == (1, 2)
    assert progress.status == MISSING
    assert progress.courses_remaining == 1
    assert progress.completed_credits == 3
    assert progress.planned_credits == 6


def test_min_credits_requirement(db):
    a, b = add_course(db, "CMPT 300", 4), add_course(db, "CMPT 301", 3)
    requirement = ProgramRequirement(program_code="X", name="Credits", min_credits=6)
    requirement.courses = [
        ProgramRequirementCourse(course=a, course_id=a.id),
        ProgramRequirementCourse(course=b, course_id=b.id),
    ]

    assert requirement_progress(requirement, set(), {a.id}).status == MISSING
    assert requirement_progress(requirement, set(), {a.id, b.id}).status == PLANNED
    assert requirement_progress(requirement, {a.id, b.id}, set()).credits_remaining == 0


def test_get_plan_progress_uses_plan_courses(db, loaded):
    courses, _, _ = loaded
    plan = Plan(user_id=1, name="p")
    plan.plan_courses = [
        PlanCourse(course_id=courses["CMPT 376W"].id, course=courses["CMPT 376W"],
                   year=1, season="fall")
    ]

    progress = get_plan_progress(db, plan, "cmpt-major")
    by = {p.requirement.name: p for p in progress}

    assert by["Writing"].status == PLANNED
    assert by["Lower Division"].status == MISSING


def test_unknown_program_returns_none(db):
    assert get_plan_progress(db, Plan(user_id=1, name="p"), "NOPE") is None


# ---------- API ----------

def sign_up(client, email):
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": PASSWORD, "username": "Test user"},
    )
    assert response.status_code == 201


@pytest.fixture
def api_courses(session_factory, data):
    with session_factory() as db:
        seed_courses(db, all_codes(data))
        load_requirements(db, data)
        db.commit()
        return {c.course_code: c.id for c in db.scalars(select(Course))}


def test_requirements_endpoint(client, api_courses):
    response = client.get("/api/programs/CMPT_MAJOR/requirements")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 7
    lower = body[0]
    assert lower["name"] == "Lower Division"
    assert lower["minCourses"] == 13
    flagged = [c for c in lower["courses"] if c["needsPermission"]]
    assert len(flagged) == 4
    assert {c["groupLabel"] for c in lower["courses"]} >= {"MATH 232/MATH 240", None}


def test_requirements_endpoint_accepts_dash_code(client, api_courses):
    assert client.get("/api/programs/cmpt-major/requirements").status_code == 200


def test_requirements_endpoint_unknown_program(client):
    assert client.get("/api/programs/NOPE/requirements").status_code == 404


def test_progress_requires_login(client):
    assert client.get("/api/plans/1/progress").status_code == 401


def test_progress_for_own_plan(client, api_courses):
    sign_up(client, "alice@sfu.ca")
    plan = client.post("/api/plans", json={"name": "Plan"}).json()
    for code, season in [("CMPT 376W", "fall"), ("CMPT 307", "spring")]:
        response = client.post(
            f"/api/plans/{plan['id']}/courses",
            json={"courseId": api_courses[code], "year": 1, "season": season},
        )
        assert response.status_code == 201

    response = client.get(f"/api/plans/{plan['id']}/progress")

    assert response.status_code == 200
    body = response.json()
    assert body["planId"] == plan["id"]
    assert body["programCode"] == "CMPT_MAJOR"
    statuses = [(r["name"], r["status"]) for r in body["requirements"]]
    assert ("Writing", "planned") in statuses
    assert ("Breadth", "planned") in statuses       # CMPT 307
    assert ("Depth", "missing") in statuses
    writing = next(r for r in body["requirements"] if r["name"] == "Writing")
    assert writing["plannedCredits"] == 3
    assert writing["countedCourses"][0]["courseCode"] == "CMPT 376W"


def test_progress_unknown_program(client):
    sign_up(client, "alice@sfu.ca")
    plan = client.post("/api/plans", json={"name": "Plan"}).json()

    response = client.get(f"/api/plans/{plan['id']}/progress", params={"program": "NOPE"})

    assert response.status_code == 404


def test_progress_hides_other_users_plans(make_client, api_courses):
    alice, bob = make_client(), make_client()
    sign_up(alice, "alice@sfu.ca")
    sign_up(bob, "bob@sfu.ca")
    plan = alice.post("/api/plans", json={"name": "Plan"}).json()

    assert bob.get(f"/api/plans/{plan['id']}/progress").status_code == 404
