"""Simple entry point for running the project from the command line."""

from __future__ import annotations

from .job import JobDescription
from .user_profile import UserProfile


def main() -> None:
    user = UserProfile(
        name="Aisha Khan",
        email="aisha@example.com",
        skills=["Python", "SQL", "Git", "HTML"],
        projects=["Built a Flask dashboard"],
        target_company="Example Technologies",
        target_role="Python Developer",
    )

    job = JobDescription(
        company_name="Example Technologies",
        job_title="Python Developer",
        required_skills=["Python", "SQL", "Git", "REST APIs", "FastAPI", "Docker"],
        preferred_skills=["AWS"],
    )

    result = user.compare_to_job(job)
    print("Career Skill Match Report")
    print("=" * 30)
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
