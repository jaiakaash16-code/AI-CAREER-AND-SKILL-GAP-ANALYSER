from backend.user_profile import UserProfile
from backend.job import JobDescription


def test_skill_match_detects_overlap_and_gaps():
    user = UserProfile(
        name="Aisha Khan",
        email="aisha@example.com",
        skills=["Python", "SQL", "Git", "HTML"],
        projects=["Built a Flask dashboard"],
    )

    job = JobDescription(
        company_name="Example Technologies",
        job_title="Python Developer",
        required_skills=["Python", "SQL", "Git", "REST APIs", "FastAPI", "Docker"],
        preferred_skills=["AWS"],
    )

    result = user.compare_to_job(job)

    assert result["matching_skills"] == ["Python", "SQL", "Git"]
    assert result["missing_skills"] == ["REST APIs", "FastAPI", "Docker"]
    assert result["match_percentage"] == 50


def test_skill_match_handles_empty_user_skills():
    user = UserProfile(name="Sam", email="sam@example.com", skills=[])
    job = JobDescription(
        company_name="Example Tech",
        job_title="Backend Engineer",
        required_skills=["Python", "SQL"],
    )

    result = user.compare_to_job(job)

    assert result["matching_skills"] == []
    assert result["missing_skills"] == ["Python", "SQL"]
    assert result["match_percentage"] == 0


def test_generate_resume_creates_targeted_summary_and_skills():
    user = UserProfile(
        name="Aisha Khan",
        email="aisha@example.com",
        skills=["Python", "SQL", "Git", "HTML"],
        experience=["Built internal dashboard tools using Python and SQL"],
        projects=["Customer analytics dashboard"],
    )

    job = JobDescription(
        company_name="Example Technologies",
        job_title="Python Developer",
        required_skills=["Python", "SQL", "Git", "REST APIs", "FastAPI", "Docker"],
    )

    resume = user.generate_resume(job)

    assert resume["candidate_name"] == "Aisha Khan"
    assert resume["target_role"] == "Python Developer"
    assert "Python Developer" in resume["professional_summary"]
    assert "Python" in resume["skills"]
    assert "REST APIs" in resume["skills"]
    assert "FastAPI" in resume["skills"]


def test_generate_learning_roadmap_prioritizes_missing_skills():
    user = UserProfile(
        name="Aisha Khan",
        email="aisha@example.com",
        skills=["Python", "SQL", "Git"],
    )

    job = JobDescription(
        company_name="Example Technologies",
        job_title="Python Developer",
        required_skills=["Python", "SQL", "Git", "REST APIs", "FastAPI", "Docker"],
    )

    roadmap = user.generate_learning_roadmap(job)

    assert roadmap[0]["skill"] == "REST APIs"
    assert roadmap[1]["skill"] == "FastAPI"
    assert roadmap[2]["skill"] == "Docker"
    assert roadmap[0]["priority"] == 1


def test_api_analysis_returns_match_report():
    from backend.api import app
    from fastapi.testclient import TestClient

    client = TestClient(app)

    payload = {
        "name": "Aisha Khan",
        "email": "aisha@example.com",
        "skills": ["Python", "SQL", "Git", "HTML"],
        "experience": ["Built internal dashboard tools using Python and SQL"],
        "projects": ["Customer analytics dashboard"],
        "job": {
            "company_name": "Example Technologies",
            "job_title": "Python Developer",
            "required_skills": ["Python", "SQL", "Git", "REST APIs", "FastAPI", "Docker"],
        },
    }

    response = client.post("/analyze", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["match_percentage"] == 50
    assert data["matching_skills"] == ["Python", "SQL", "Git"]
    assert data["missing_skills"] == ["REST APIs", "FastAPI", "Docker"]


def test_resume_parser_extracts_basic_fields_from_text(tmp_path):
    from backend.resume_parser import extract_resume_data

    file_path = tmp_path / "resume.txt"
    file_path.write_text(
        "Aisha Khan\n"
        "aisha.khan@email.com\n"
        "Python, SQL, FastAPI, Docker\n"
        "Experience: Built REST APIs with Python and FastAPI.\n"
        "Education: BSc Computer Science\n"
        "Project: Inventory dashboard\n",
        encoding="utf-8",
    )

    result = extract_resume_data(file_path)

    assert result["name"] == "Aisha Khan"
    assert result["email"] == "aisha.khan@email.com"
    assert "Python" in result["skills"]
    assert "FastAPI" in result["skills"]
    assert result["education"]
    assert result["experience"]


def test_gemini_config_reads_env(monkeypatch):
    from backend.config import get_gemini_api_key

    monkeypatch.setenv("GEMINI_API_KEY", "demo-gemini-key")

    assert get_gemini_api_key() == "demo-gemini-key"


def test_api_roadmap_returns_prioritized_skills():
    from backend.api import app
    from fastapi.testclient import TestClient

    client = TestClient(app)

    payload = {
        "name": "Aisha Khan",
        "email": "aisha@example.com",
        "skills": ["Python", "SQL", "Git"],
        "job": {
            "company_name": "Example Technologies",
            "job_title": "Python Developer",
            "required_skills": ["Python", "SQL", "Git", "REST APIs", "FastAPI", "Docker"],
        },
    }

    response = client.post("/roadmap", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data[0]["skill"] == "REST APIs"
    assert data[1]["skill"] == "FastAPI"
    assert data[2]["skill"] == "Docker"
