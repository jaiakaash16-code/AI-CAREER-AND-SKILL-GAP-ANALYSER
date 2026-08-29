"""User profile and skill matching logic."""

from __future__ import annotations

from typing import Iterable, List, Optional, Dict, Any

from .job import JobDescription


def _normalize_skills(skills: Optional[Iterable[str]]) -> List[str]:
    if not skills:
        return []

    normalized = []
    seen = set()
    for skill in skills:
        cleaned = str(skill).strip()
        if cleaned and cleaned.lower() not in seen:
            normalized.append(cleaned)
            seen.add(cleaned.lower())
    return normalized


class UserProfile:
    def __init__(
        self,
        name: str,
        email: str,
        skills: Optional[Iterable[str]] = None,
        education: Optional[List[str]] = None,
        experience: Optional[List[str]] = None,
        projects: Optional[List[str]] = None,
        certifications: Optional[List[str]] = None,
        target_company: Optional[str] = None,
        target_role: Optional[str] = None,
    ) -> None:
        self.name = name
        self.email = email
        self.skills = _normalize_skills(skills)
        self.education = education or []
        self.experience = experience or []
        self.projects = projects or []
        self.certifications = certifications or []
        self.target_company = target_company
        self.target_role = target_role

    def add_skill(self, skill: str) -> None:
        cleaned = skill.strip() if skill else ""
        if cleaned and cleaned.lower() not in {s.lower() for s in self.skills}:
            self.skills.append(cleaned)

    def compare_to_job(self, job: JobDescription) -> Dict[str, Any]:
        job_skills = _normalize_skills(job.required_skills)
        user_skills = _normalize_skills(self.skills)

        matching_skills = []
        for skill in job_skills:
            if skill in user_skills:
                matching_skills.append(skill)

        missing_skills = [skill for skill in job_skills if skill not in user_skills]

        match_percentage = 0
        if job_skills:
            match_percentage = round((len(matching_skills) / len(job_skills)) * 100)

        return {
            "user_name": self.name,
            "target_company": job.company_name,
            "target_role": job.job_title,
            "matching_skills": matching_skills,
            "missing_skills": missing_skills,
            "match_percentage": match_percentage,
            "total_required_skills": len(job_skills),
        }

    def generate_resume(self, job: JobDescription) -> Dict[str, Any]:
        job_skills = _normalize_skills(job.required_skills)
        user_skills = _normalize_skills(self.skills)

        skills_for_resume = list(dict.fromkeys(user_skills + job_skills))

        summary = (
            f"{self.name} is a motivated {job.job_title} candidate with experience in "
            f"building practical data and application solutions. "
            f"The profile includes experience in Python, SQL, and project-based work "
            f"that supports the responsibilities of a {job.job_title} role at "
            f"{job.company_name}."
        )

        return {
            "candidate_name": self.name,
            "target_role": job.job_title,
            "company_name": job.company_name,
            "professional_summary": summary,
            "skills": skills_for_resume,
            "experience": self.experience,
            "projects": self.projects,
        }

    def generate_learning_roadmap(self, job: JobDescription) -> List[Dict[str, Any]]:
        required_skills = _normalize_skills(job.required_skills)
        user_skills = _normalize_skills(self.skills)

        missing = [skill for skill in required_skills if skill not in user_skills]

        roadmap = []
        priority_map = {
            "REST APIs": "Build a small API with Flask or FastAPI and test endpoints.",
            "FastAPI": "Create a CRUD REST API with validation, dependency injection, and JWT basics.",
            "Docker": "Containerize an app, build an image, and run it locally with Docker Compose.",
        }

        for index, skill in enumerate(missing, start=1):
            roadmap.append(
                {
                    "priority": index,
                    "skill": skill,
                    "goal": f"Learn {skill} to meet the {job.job_title} role requirement.",
                    "action": priority_map.get(skill, f"Study {skill}, build a mini project, and document the result."),
                }
            )

        return roadmap

    def __repr__(self) -> str:
        return (
            f"UserProfile(name={self.name!r}, email={self.email!r}, "
            f"skills={self.skills!r}, target_role={self.target_role!r})"
        )
