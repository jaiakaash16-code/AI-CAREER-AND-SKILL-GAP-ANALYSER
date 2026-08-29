"""Job-related models for the career analyzer."""

from __future__ import annotations

from typing import Iterable, List, Optional


def _normalize_skills(skills: Optional[Iterable[str]]) -> List[str]:
    if not skills:
        return []

    normalized = []
    for skill in skills:
        cleaned = str(skill).strip()
        if cleaned:
            normalized.append(cleaned)
    return normalized


class JobDescription:
    def __init__(
        self,
        company_name: str,
        job_title: str,
        required_skills: Optional[Iterable[str]] = None,
        preferred_skills: Optional[Iterable[str]] = None,
        job_description: str = "",
        experience_requirements: Optional[Iterable[str]] = None,
    ) -> None:
        self.company_name = company_name
        self.job_title = job_title
        self.job_description = job_description
        self.required_skills = _normalize_skills(required_skills)
        self.preferred_skills = _normalize_skills(preferred_skills)
        self.experience_requirements = _normalize_skills(experience_requirements)

    def __repr__(self) -> str:
        return (
            f"JobDescription(company_name={self.company_name!r}, "
            f"job_title={self.job_title!r}, required_skills={self.required_skills!r})"
        )
