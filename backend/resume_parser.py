"""Utilities for extracting structured data from uploaded resume files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Union

from pypdf import PdfReader


SKILL_HINTS = [
    "Python",
    "SQL",
    "FastAPI",
    "Docker",
    "JavaScript",
    "React",
    "Node.js",
    "Flask",
    "REST APIs",
    "Git",
    "HTML",
    "CSS",
    "AWS",
    "Machine Learning",
    "Data Analysis",
    "API Development",
]


def _extract_text_from_pdf(path: Union[str, Path]) -> str:
    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    return "\n".join(pages)


def _extract_text_from_file(file_path: Union[str, Path]) -> str:
    path = Path(file_path)
    if path.suffix.lower() == ".pdf":
        return _extract_text_from_pdf(path)

    return path.read_text(encoding="utf-8", errors="ignore")


def _extract_email(text: str) -> str:
    match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    return match.group(0) if match else ""


def _extract_name(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    first_line = lines[0]
    if "@" not in first_line and len(first_line.split()) >= 2:
        return first_line
    for line in lines[1:]:
        if len(line.split()) >= 2 and "@" not in line:
            return line
    return ""


def _extract_skills(text: str) -> List[str]:
    found = []
    for skill in SKILL_HINTS:
        if re.search(rf"\b{re.escape(skill)}\b", text, flags=re.IGNORECASE):
            found.append(skill)
    return found


def _extract_sections(text: str) -> Dict[str, List[str]]:
    education = []
    experience = []
    projects = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        lowered = stripped.lower()
        if "education" in lowered:
            education.append(stripped)
        elif "experience" in lowered or "work history" in lowered:
            experience.append(stripped)
        elif "project" in lowered:
            projects.append(stripped)
        elif stripped.endswith(":"):
            continue
        elif any(keyword in lowered for keyword in ["bsc", "msc", "degree", "university", "college", "diploma"]):
            education.append(stripped)

    return {
        "education": education,
        "experience": experience,
        "projects": projects,
    }


def extract_resume_data(file_path) -> Dict[str, object]:
    path = Path(file_path)
    text = _extract_text_from_file(path)
    sections = _extract_sections(text)
    result = {
        "name": _extract_name(text),
        "email": _extract_email(text),
        "skills": _extract_skills(text),
        "education": sections["education"],
        "experience": sections["experience"],
        "projects": sections["projects"],
        "source": "pdf" if path.suffix.lower() == ".pdf" else "text",
        "ai_ready": True,
    }
    return result
