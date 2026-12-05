import sys
import pytest

from app import import_courses as import_script
from app.services.sfu_courses import SFUCoursesAPIError, SFUCoursesTimeoutError

@pytest.mark.parametrize(
    "error", [
        SFUCoursesTimeoutError("Request timed out"), SFUCoursesAPIError ("API request failed")
    ],
)
def test_api_failure_without_import(error, monkeypatch, capsys):
    class FakeClient:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def get_courses(self, dept):
            raise error

    monkeypatch.setattr(import_script, "SFUCoursesClient", FakeClient)

    def unexpected_database_access():
        raise AssertionError("Database should not be accessed")

    monkeypatch.setattr(import_script, "SessionLocal", unexpected_database_access)
    monkeypatch.setattr(sys, "argv", ["import_courses.py"])

    with pytest.raises(SystemExit) as exc:
        import_script.main()

    assert exc.value.code == 1
    assert "Course refresh failed" in capsys.readouterr().err

def test_import_success(monkeypatch, capsys):
    imported_courses = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def get_courses(self, dept):
             return [f"{dept} course"]

    class FakeSession:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc_value, traceback):
            pass

    def fake_import_courses(db, courses):
        imported_courses.extend(courses)
        return "Import Successful"

    monkeypatch.setattr(import_script, "SFUCoursesClient", FakeClient)
    monkeypatch.setattr(import_script, "SessionLocal", FakeSession)
    monkeypatch.setattr(import_script, "import_courses", fake_import_courses)
    monkeypatch.setattr(sys, "argv", ["import_courses.py", "--dept", "CMPT", "MACM"])

    import_script.main()

    assert imported_courses == ["CMPT course", "MACM course"]
    assert "Import Successful" in capsys.readouterr().out