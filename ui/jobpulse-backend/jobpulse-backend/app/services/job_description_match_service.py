from __future__ import annotations

from sqlalchemy.orm import Session

from app.ml.preprocessing.skill_extractor import get_extractor
from app.models.enums import ResumeStatus
from app.models.resume import Resume, ResumeAnalysis
from app.models.user import User
from app.recommender.skills_matcher import SkillMatcher


class JobDescriptionMatchError(Exception):
    def __init__(self, code: str, message: str, status_code: int):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def match_job_description(
    db: Session,
    user: User,
    description: str,
    file_name: str,
) -> dict:
    resume = (
        db.query(Resume)
        .join(ResumeAnalysis)
        .filter(
            Resume.user_id == user.id,
            Resume.status == ResumeStatus.COMPLETED,
        )
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .first()
    )
    if not resume or not resume.analysis:
        raise JobDescriptionMatchError(
            "CV_ANALYSIS_REQUIRED",
            "Analyze a CV before matching a job description.",
            409,
        )

    extracted = get_extractor().extract_skills(description)
    required_skills = sorted({skill for skills in extracted.values() for skill in skills})
    if not required_skills:
        raise JobDescriptionMatchError(
            "NO_JOB_SKILLS",
            "No supported technical skills were detected in this job description.",
            400,
        )

    candidate_skills = set(resume.analysis.skills_found or [])
    matcher = SkillMatcher()
    matched, missing = matcher.find_matches(candidate_skills, set(required_skills))
    normalized_required = matcher.normalize_skills(required_skills)
    score = round((len(matched) / len(normalized_required)) * 100) if normalized_required else 0

    return {
        "file_name": file_name,
        "match_score": score,
        "required_skills": sorted(normalized_required),
        "matched_skills": sorted(matched),
        "missing_skills": sorted(missing),
    }
