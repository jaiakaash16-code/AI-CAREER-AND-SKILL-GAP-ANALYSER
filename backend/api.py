"""API layer for the AI career analyzer."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import tempfile

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .job import JobDescription
from .resume_parser import extract_resume_data
from .user_profile import UserProfile
from .knowledge_base import KnowledgeBase


class JobInput(BaseModel):
    company_name: str
    job_title: str
    required_skills: List[str]
    preferred_skills: Optional[List[str]] = None
    job_description: str = ""
    experience_requirements: Optional[List[str]] = None


class ProfileInput(BaseModel):
    name: str
    email: str
    skills: Optional[List[str]] = None
    education: Optional[List[str]] = None
    experience: Optional[List[str]] = None
    projects: Optional[List[str]] = None
    certifications: Optional[List[str]] = None
    target_company: Optional[str] = None
    target_role: Optional[str] = None
    job: Optional[JobInput] = None


class SearchInput(BaseModel):
    query: str
    document_ids: Optional[List[str]] = None
    limit: int = 10


class ChatInput(SearchInput):
    pass


_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="AI Career & Skill Gap Analyzer")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
knowledge_base = KnowledgeBase()

if _FRONTEND_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")


from fastapi.responses import HTMLResponse

@app.get("/", response_class=HTMLResponse)
def serve_frontend():
    index_path = _FRONTEND_DIR / "index.html"
    if index_path.is_file():
        return index_path.read_text(encoding="utf-8")
    return HTMLResponse("<h1>AI Career & Skill Gap Analyzer</h1><p>Frontend not found.</p>", status_code=200)


@app.get("/health")
def knowledge_health() -> Dict[str, Any]:
    return knowledge_base.health()


@app.get("/health/vector-db")
def vector_health() -> Dict[str, Any]:
    return knowledge_base.health()


@app.get("/health/embedding")
def embedding_health() -> Dict[str, str]:
    return {"status": "ok", "mode": "local lexical-vector retrieval", "model": "TF-IDF vocabulary persisted with document chunks"}


@app.post("/documents/upload")
async def upload_documents(files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    documents = []
    for file in files:
        try:
            document = knowledge_base.add_document(file.filename or "document.pdf", await file.read())
            if document["processing_status"] != "ready":
                document = knowledge_base.process_document(document["document_id"])
            documents.append(document)
        except (ValueError, KeyError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=422, detail=f"Unable to process PDF: {error}") from error
    return {"documents": documents}


@app.get("/documents")
def list_documents() -> List[Dict[str, Any]]:
    return knowledge_base.list_documents()


@app.get("/documents/{document_id}")
def get_document(document_id: str) -> Dict[str, Any]:
    document = knowledge_base.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.delete("/documents/{document_id}")
def delete_document(document_id: str) -> Dict[str, bool]:
    if not knowledge_base.delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"deleted": True}


@app.post("/documents/{document_id}/process")
def process_document(document_id: str) -> Dict[str, Any]:
    try:
        return knowledge_base.process_document(document_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/documents/{document_id}/status")
def document_status(document_id: str) -> Dict[str, Any]:
    document = knowledge_base.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return {key: document[key] for key in ("document_id", "processing_status", "processing_progress", "processing_error", "page_count", "chunk_count")}


@app.get("/documents/{document_id}/pages/{page}")
def document_page(document_id: str, page: int) -> Dict[str, Any]:
    with knowledge_base._connect() as db:
        row = db.execute("SELECT * FROM pages WHERE document_id=? AND page=?", (document_id, page)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Page not found")
    return dict(row)


@app.get("/documents/{document_id}/chunks/{chunk_id}")
def document_chunk(document_id: str, chunk_id: str) -> Dict[str, Any]:
    with knowledge_base._connect() as db:
        row = db.execute("SELECT * FROM chunks WHERE document_id=? AND chunk_id=?", (document_id, chunk_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Chunk not found")
    return dict(row)


@app.post("/search")
def search_documents(request: SearchInput) -> Dict[str, Any]:
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    return {"query": request.query, "results": knowledge_base.search(request.query, request.document_ids, max(1, min(request.limit, 50)))}


@app.post("/chat")
def chat_documents(request: ChatInput) -> Dict[str, Any]:
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    return knowledge_base.answer(request.query, request.document_ids, max(1, min(request.limit, 10)))


@app.post("/analyze")
def analyze_profile(profile: ProfileInput) -> Dict[str, Any]:
    user = UserProfile(
        name=profile.name,
        email=profile.email,
        skills=profile.skills or [],
        education=profile.education,
        experience=profile.experience,
        projects=profile.projects,
        certifications=profile.certifications,
        target_company=profile.target_company,
        target_role=profile.target_role,
    )

    if profile.job is None:
        raise HTTPException(status_code=400, detail="A job payload is required.")

    job = JobDescription(
        company_name=profile.job.company_name,
        job_title=profile.job.job_title,
        required_skills=profile.job.required_skills,
        preferred_skills=profile.job.preferred_skills,
        job_description=profile.job.job_description,
        experience_requirements=profile.job.experience_requirements,
    )

    return user.compare_to_job(job)


@app.post("/resume")
def generate_resume(profile: ProfileInput) -> Dict[str, Any]:
    user = UserProfile(
        name=profile.name,
        email=profile.email,
        skills=profile.skills or [],
        education=profile.education,
        experience=profile.experience,
        projects=profile.projects,
        certifications=profile.certifications,
        target_company=profile.target_company,
        target_role=profile.target_role,
    )

    if profile.job is None:
        raise HTTPException(status_code=400, detail="A job payload is required.")

    job = JobDescription(
        company_name=profile.job.company_name,
        job_title=profile.job.job_title,
        required_skills=profile.job.required_skills,
        preferred_skills=profile.job.preferred_skills,
        job_description=profile.job.job_description,
        experience_requirements=profile.job.experience_requirements,
    )

    return user.generate_resume(job)


@app.post("/roadmap")
def generate_roadmap(profile: ProfileInput) -> List[Dict[str, Any]]:
    user = UserProfile(
        name=profile.name,
        email=profile.email,
        skills=profile.skills or [],
        education=profile.education,
        experience=profile.experience,
        projects=profile.projects,
        certifications=profile.certifications,
        target_company=profile.target_company,
        target_role=profile.target_role,
    )

    if profile.job is None:
        raise HTTPException(status_code=400, detail="A job payload is required.")

    job = JobDescription(
        company_name=profile.job.company_name,
        job_title=profile.job.job_title,
        required_skills=profile.job.required_skills,
        preferred_skills=profile.job.preferred_skills,
        job_description=profile.job.job_description,
        experience_requirements=profile.job.experience_requirements,
    )

    return user.generate_learning_roadmap(job)


@app.post("/upload-resume")
async def upload_resume(
    file: UploadFile = File(...),
    company_name: Optional[str] = None,
    job_title: Optional[str] = None,
    required_skills: Optional[str] = None,
) -> Dict[str, Any]:
    content = await file.read()
    suffix = ".pdf" if (file.filename or "").lower().endswith(".pdf") else ".txt"
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        temp_file.write(content)
        temp_file.close()
        extracted = extract_resume_data(temp_file.name)
    finally:
        import os
        os.unlink(temp_file.name)

    response = {"message": "Resume uploaded and parsed successfully", "resume": extracted}

    if company_name and job_title and required_skills:
        user = UserProfile(
            name=extracted.get("name", ""),
            email=extracted.get("email", ""),
            skills=extracted.get("skills", []),
            education=extracted.get("education", []),
            experience=extracted.get("experience", []),
            projects=extracted.get("projects", []),
            target_company=company_name,
            target_role=job_title,
        )
        job = JobDescription(
            company_name=company_name,
            job_title=job_title,
            required_skills=[skill.strip() for skill in required_skills.split(",") if skill.strip()],
        )
        response["analysis"] = user.compare_to_job(job)
        response["resume_summary"] = user.generate_resume(job)
        response["roadmap"] = user.generate_learning_roadmap(job)

    return response
