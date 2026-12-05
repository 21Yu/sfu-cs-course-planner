"""Load degree requirements from a JSON file into the database.

    docker compose exec backend python -m app.load_requirements
    docker compose exec backend python -m app.load_requirements --file app/data/cmpt_major.json

Run ``python -m app.import_courses --dept CMPT MACM MATH STAT`` first, so the
courses the requirements point to exist.
"""

import argparse
import sys
from pathlib import Path

from app.db import SessionLocal
from app.services.requirements_import import load_requirements_file

DEFAULT_FILE = Path(__file__).parent / "data" / "cmpt_major.json"


def main():
    parser = argparse.ArgumentParser(description="Load degree requirements into the database")
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_FILE,
        help="Requirements JSON file (default: app/data/cmpt_major.json)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with an error if any course in the file is missing from the database",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        stats = load_requirements_file(db, args.file)

    print(
        f"{stats.program_code}: loaded {stats.requirements} requirements "
        f"with {stats.links} course links."
    )
    if stats.missing_courses:
        print(
            f"Skipped {len(stats.missing_courses)} courses that are not in the database "
            f"(run app.import_courses first): {', '.join(stats.missing_courses)}",
            file=sys.stderr,
        )
        if args.strict:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
