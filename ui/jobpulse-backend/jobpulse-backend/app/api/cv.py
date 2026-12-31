import uuid
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.storage import get_storage_backend
from app.database import get_db
from app.ml.preprocessing import cv_parser
from app.ml.preprocessing.cv_parser import SUPPORTED_EXTENSIONS
from app.models.enums import ResumeStatus
from app.models.resume import Resume
from app.models.user import User
from app.schemas.cv import (
    CVAnalysisOut,
    JobDescriptionMatchOut,
    LatestResumeOut,
    ResumeStatusOut,
    ResumeUploadOut,
    SkillOut,
)
from app.services.cv_service import process_resume
from app.services.job_description_match_service import (
    JobDescriptionMatchError,
    match_job_description,
)

router = APIRouter(prefix="/api/cv", tags=["cv"])
settings = get_settings()


def _error(code: str, message: str, status_code: int, details: dict | None = None):
    return HTTPException(status_code=status_code, detail={"error": {"code": code, "message": message, "details": details or {}}})


def _get_owned_resume(db: Session, cv_id: uuid.UUID, user: User) -> Resume:
    resume = db.query(Resume).filter(Resume.id == cv_id).first()
    if not resume:
        raise _error("RESUME_NOT_FOUND", "CV not found.", status.HTTP_404_NOT_FOUND)
    if resume.user_id != user.id:
        raise _error("FORBIDDEN", "You do not have access to this CV.", status.HTTP_403_FORBIDDEN)
    return resume


def _analysis_out(resume: Resume) -> CVAnalysisOut | None:
    analysis = resume.analysis
    if not analysis:
        return None
    return CVAnalysisOut(
        resume_id=resume.id,
        cv_score=analysis.cv_score,
        score_type=analysis.score_type,
        tech_category=analysis.tech_category,
        tech_category_confidence=analysis.tech_category_confidence,
        classifier_available=analysis.classifier_available,
        skills=[SkillOut(name=skill) for skill in analysis.skills_found],
        years_experience=analysis.years_experience,
        education=analysis.education,
        certifications=analysis.certifications,
        seniority_level=analysis.seniority_level,
        strengths=analysis.strengths,
        weaknesses=analysis.weaknesses,
        missing_skills=analysis.missing_skills,
        non_tech_detected=len(analysis.skills_found) <= 2,
        created_at=analysis.created_at,
    )


@router.post("/upload", response_model=ResumeUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_cv(
    file: UploadFile,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in SUPPORTED_EXTENSIONS:
        raise _error("UNSUPPORTED_FILE_TYPE", "Only PDF and DOCX files are accepted.", status.HTTP_400_BAD_REQUEST)

    contents = await file.read()
    max_bytes = settings.MAX_CV_UPLOAD_MB * 1024 * 1024
    if len(contents) == 0:
        raise _error("EMPTY_FILE", "Uploaded file is empty.", status.HTTP_400_BAD_REQUEST)
    if len(contents) > max_bytes:
        raise _error("FILE_TOO_LARGE", f"File exceeds {settings.MAX_CV_UPLOAD_MB}MB limit.", status.HTTP_400_BAD_REQUEST)

    storage = get_storage_backend()
    storage_key = storage.save(contents, file.filename)

    resume = Resume(
        user_id=current_user.id,
        original_filename=file.filename,
        storage_key=storage_key,
        status=ResumeStatus.UPLOADING,
        stage="UPLOADING",
        progress=10,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    return ResumeUploadOut(resume_id=resume.id, status=resume.status.value, uploaded_at=resume.uploaded_at)


@router.get("/latest", response_model=LatestResumeOut | None)
def get_latest_resume(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    resume = (
        db.query(Resume)
        .filter(Resume.user_id == current_user.id)
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .first()
    )
    if not resume:
        return None
    return LatestResumeOut(
        resume_id=resume.id,
        original_filename=resume.original_filename,
        status=resume.status.value,
        stage=resume.stage,
        progress=resume.progress,
        uploaded_at=resume.uploaded_at,
        analysis=_analysis_out(resume),
    )


@router.get("/{cv_id}/file")
def download_cv(cv_id: uuid.UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    resume = _get_owned_resume(db, cv_id, current_user)
    if not resume.storage_key:
        raise _error("FILE_UNAVAILABLE", "CV file is no longer available.", status.HTTP_410_GONE)
    storage = get_storage_backend()
    file_path = Path(storage.read_path(resume.storage_key))
    if not file_path.is_file():
        storage.cleanup_read_path(str(file_path))
        raise _error("FILE_UNAVAILABLE", "CV file is no longer available.", status.HTTP_410_GONE)
    return FileResponse(
        file_path,
        filename=resume.original_filename,
        headers={"Cache-Control": "private, no-store"},
        background=BackgroundTask(storage.cleanup_read_path, str(file_path)),
    )


@router.post("/{cv_id}/analyze", response_model=ResumeStatusOut, status_code=status.HTTP_202_ACCEPTED)
def analyze_cv(
    cv_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = _get_owned_resume(db, cv_id, current_user)
    if resume.status == ResumeStatus.COMPLETED:
        raise _error("ALREADY_ANALYZED", "This CV has already been analyzed.", status.HTTP_409_CONFLICT)
    if not resume.storage_key:
        raise _error("FILE_UNAVAILABLE", "Uploaded file is no longer available for analysis.", status.HTTP_410_GONE)

    try:
        from app.workers.tasks import analyze_resume_task

        analyze_resume_task.delay(str(resume.id))
    except Exception:
        # Celery/Redis not reachable in this environment (e.g. local dev
        # without a broker running) - fall back to an in-process background
        # task so the endpoint still returns immediately without blocking.
        from app.database import SessionLocal

        def _run():
            worker_db = SessionLocal()
            try:
                fresh = worker_db.query(Resume).filter(Resume.id == resume.id).first()
                if fresh:
                    process_resume(worker_db, fresh)
            finally:
                worker_db.close()

        background_tasks.add_task(_run)

    resume.status = ResumeStatus.PREPROCESSING
    resume.stage = "PREPROCESSING"
    resume.progress = 15
    db.add(resume)
    db.commit()

    return ResumeStatusOut(status=resume.status.value, stage=resume.stage, progress=resume.progress)


@router.get("/{cv_id}/status", response_model=ResumeStatusOut)
def get_status(cv_id: uuid.UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    resume = _get_owned_resume(db, cv_id, current_user)
    return ResumeStatusOut(status=resume.status.value, stage=resume.stage, progress=resume.progress, error_message=resume.error_message)


@router.get("/{cv_id}", response_model=CVAnalysisOut)
def get_analysis(cv_id: uuid.UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    resume = _get_owned_resume(db, cv_id, current_user)
    result = _analysis_out(resume)
    if not result:
        raise _error("ANALYSIS_NOT_READY", "CV analysis is not complete yet.", status.HTTP_409_CONFLICT)
    return result


@router.post("/match-job-description", response_model=JobDescriptionMatchOut)
async def match_uploaded_job_description(
    file: UploadFile,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_name = file.filename or ""
    suffix = Path(file_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS | {".txt"}:
        raise _error(
            "UNSUPPORTED_FILE_TYPE",
            "Only PDF, DOCX, and TXT job descriptions are accepted.",
            status.HTTP_400_BAD_REQUEST,
        )

    max_bytes = settings.MAX_CV_UPLOAD_MB * 1024 * 1024
    contents = await file.read(max_bytes + 1)
    if not contents:
        raise _error("EMPTY_FILE", "Uploaded file is empty.", status.HTTP_400_BAD_REQUEST)
    if len(contents) > max_bytes:
        raise _error(
            "FILE_TOO_LARGE",
            f"File exceeds {settings.MAX_CV_UPLOAD_MB}MB limit.",
            status.HTTP_400_BAD_REQUEST,
        )

    if suffix == ".txt":
        try:
            description = contents.decode("utf-8-sig").strip()
        except UnicodeDecodeError as exc:
            raise _error(
                "INVALID_JOB_DESCRIPTION",
                "TXT job descriptions must use UTF-8 encoding.",
                status.HTTP_400_BAD_REQUEST,
            ) from exc
    else:
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                file_path = Path(temp_dir) / f"job-description{suffix}"
                file_path.write_bytes(contents)
                cv_parser.validate_file(file_path, max_size_bytes=max_bytes)
                description = cv_parser.extract_text(file_path)
        except cv_parser.CVParsingError as exc:
            raise _error(
                "INVALID_JOB_DESCRIPTION",
                str(exc),
                status.HTTP_400_BAD_REQUEST,
            ) from exc

    if not description.strip():
        raise _error(
            "EMPTY_JOB_DESCRIPTION",
            "No readable text was found in the uploaded job description.",
            status.HTTP_400_BAD_REQUEST,
        )

    try:
        return match_job_description(db, current_user, description, file_name)
    except JobDescriptionMatchError as exc:
        raise _error(exc.code, str(exc), exc.status_code) from exc
