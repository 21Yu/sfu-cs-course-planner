"""API response schemas."""
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse
from app.schemas.course_responses import CourseResponse, CourseSummary, ErrorResponse, PrerequisiteRead
from app.schemas.degree_progress import PlanProgressResponse, RequirementProgressResponse
from app.schemas.plan import PlanCreate, PlanDetailResponse, PlanResponse, PlanUpdate
from app.schemas.plan_courses import PlanCourseCreate, PlanCourseRead, PlanCourseUpdate
from app.schemas.program_requirement_course import ProgramRequirementCourseRead
from app.schemas.program_requirements import ProgramRequirementResponse
from app.schemas.terms import TermRead
