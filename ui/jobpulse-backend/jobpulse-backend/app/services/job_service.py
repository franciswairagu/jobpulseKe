from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.ml.preprocessing.skill_extractor import get_extractor
from app.models.enums import JobStatus
from app.models.job import Job, JobSkill, JobStatusHistory
from app.models.skill import Skill


def _get_or_create_skill(db: Session, name: str) -> Skill:
    existing = db.query(Skill).filter(func.lower(Skill.name) == name.lower()).first()
    if existing:
        return existing
    skill = Skill(name=name)
    db.add(skill)
    db.flush()
    return skill


def _parse_date(value) -> date | None:
    if value is None or value == "":
        return None
    try:
        parsed = pd.to_datetime(value, errors="coerce", format="mixed", dayfirst=True)
        if pd.isna(parsed):
            return None
        return parsed.date()
    except Exception:
        return None


def _parse_datetime(value) -> datetime | None:
    """Parse the pipeline's `scraped_at` (ISO-8601, tz-aware) to datetime."""
    if value is None or value == "" or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        parsed = pd.to_datetime(value, errors="coerce", utc=True)
        if pd.isna(parsed):
            return None
        return parsed.to_pydatetime()
    except Exception:
        return None


def _optional_text(value, current: str | None, limit: int, preserve_existing: bool) -> str | None:
    text = str(value or "").strip()
    if not text:
        return current if preserve_existing else None
    return text[:limit]


def _as_bool(value) -> bool:
    if value is None or pd.isna(value):
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def ingest_jobs_from_dataframe(
    db: Session,
    df: pd.DataFrame,
    source_default: str = "pipeline_import",
    preserve_existing_on_empty: bool = False,
) -> dict:
    """
    Maps the JobPulseKE pipeline's STANDARD_COLUMNS schema
    (job_id, source, job_title, job_description, date_posted, ...)
    onto the backend's Job/JobSkill tables.
    """
    extractor = get_extractor()
    created, updated, skipped = 0, 0, 0
    created_job_ids: list[str] = []

    for idx, row in df.iterrows():
        try:
            source = str(row.get("source") or source_default).strip() or source_default
            source_job_id = str(row.get("source_job_id") or row.get("job_id") or "").strip()
            if not source_job_id:
                continue

            job = (
                db.query(Job)
                .filter(Job.source == source, Job.source_job_id == source_job_id)
                .first()
            )
            is_new = job is None
            if is_new:
                job = Job(source=source, source_job_id=source_job_id, status=JobStatus.UNKNOWN)
                # created_at represents when JobPulse discovered the listing,
                # not the listing's potentially stale source scrape date.
                job.created_at = datetime.now(timezone.utc)

            description = str(row.get("job_description") or "")
            if preserve_existing_on_empty and not is_new and job.description:
                description = max(job.description, description, key=len)

            job.title = str(row.get("job_title") or job.title or "").strip()[:255]
            job.company = _optional_text(
                row.get("company"), job.company, 255, preserve_existing_on_empty and not is_new
            )
            job.description = description[:65535] or (
                job.description if preserve_existing_on_empty and not is_new else None
            )
            job.country = _optional_text(
                row.get("country"), job.country, 100, preserve_existing_on_empty and not is_new
            )
            job.city = _optional_text(
                row.get("location"), job.city, 100, preserve_existing_on_empty and not is_new
            )
            
            # Determine remote status from work_mode or remote_scope
            incoming_work_mode = str(row.get("work_mode") or "").strip().lower()
            remote_scope = str(row.get("remote_scope") or "").strip().lower()
            remote_eligible = row.get("remote_eligible")
            has_remote_signal = (
                incoming_work_mode not in ("", "unknown")
                or bool(remote_scope)
                or remote_eligible not in (None, "")
            )
            work_mode = incoming_work_mode
            if preserve_existing_on_empty and not is_new and work_mode in ("", "unknown"):
                work_mode = str(job.work_mode or "").strip().lower()
            if not (preserve_existing_on_empty and not is_new and not has_remote_signal):
                job.remote = (
                    incoming_work_mode in ("remote", "hybrid")
                    or remote_scope in ("global", "africa-wide")
                    or _as_bool(remote_eligible)
                )

            job.work_mode = _optional_text(
                work_mode, job.work_mode, 50, preserve_existing_on_empty and not is_new
            )
            job.employment_type = _optional_text(
                row.get("employment_type"), job.employment_type, 50, preserve_existing_on_empty and not is_new
            )
            job.source_url = _optional_text(
                row.get("vacancy_url"), job.source_url, 1000, preserve_existing_on_empty and not is_new
            )
            posted_at = _parse_date(row.get("date_posted"))
            expires_at = _parse_date(row.get("application_deadline"))
            if posted_at is not None or not (preserve_existing_on_empty and not is_new):
                job.posted_at = posted_at
            if expires_at is not None or not (preserve_existing_on_empty and not is_new):
                job.expires_at = expires_at

            if job.status == JobStatus.UNKNOWN:
                job.status = JobStatus.AVAILABLE

            db.add(job)
            db.flush()

            db.query(JobStatusHistory).filter(
                JobStatusHistory.job_id == job.id,
                JobStatusHistory.source == "ingestion",
                JobStatusHistory.status == job.status,
            )
            db.add(JobStatusHistory(job_id=job.id, status=job.status, source="ingestion", confidence=1.0))

            extracted = extractor.extract_skills(description)
            found_skills = {s for group in extracted.values() for s in group}
            serialized_skills = row.get("extracted_skills")
            if isinstance(serialized_skills, str) and serialized_skills.strip():
                preserved_skills = json.loads(serialized_skills)
                if not isinstance(preserved_skills, list) or not all(
                    isinstance(skill, str) for skill in preserved_skills
                ):
                    raise ValueError("extracted_skills must be a JSON array of strings")
                found_skills.update(skill.strip() for skill in preserved_skills if skill.strip())
            # Also extract from title (many descriptions are empty)
            title = str(row.get("job_title") or job.title or "")
            title_skills = extractor.extract_skills(title)
            found_skills |= {s for group in title_skills.values() for s in group}
            # Extract role-based skills from title (e.g. "Data Scientist" -> machine learning, data science)
            title_role_skills = extractor.extract_title_skills(title)
            found_skills |= {s for group in title_role_skills.values() for s in group}
            existing_links = {link.skill.name for link in job.skill_links if link.skill}
            for skill_name in found_skills - existing_links:
                skill = _get_or_create_skill(db, skill_name)
                db.add(JobSkill(job_id=job.id, skill_id=skill.id, is_preferred=False))

        except Exception:
            db.rollback()
            skipped += 1
            continue

        if is_new:
            created += 1
            created_job_ids.append(str(job.id))
        else:
            updated += 1

    db.commit()
    mark_expired_jobs(db)
    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "total_processed": created + updated,
        "created_job_ids": created_job_ids,
    }


def mark_stale_jobs_removed(db: Session, cutoff_days: int = 30) -> int:
    """Jobs not re-seen by an ingestion run in `cutoff_days` are marked
    REMOVED. This is CRUD bookkeeping, not a prediction."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=cutoff_days)
    stale_jobs = (
        db.query(Job)
        .filter(Job.status == JobStatus.AVAILABLE, Job.updated_at < cutoff)
        .all()
    )
    for job in stale_jobs:
        job.status = JobStatus.REMOVED
        db.add(job)
        db.add(JobStatusHistory(job_id=job.id, status=JobStatus.REMOVED, source="stale_cutoff", confidence=None,
                                 note=f"Not re-seen by ingestion for {cutoff_days}+ days"))
    db.commit()
    return len(stale_jobs)


def mark_expired_jobs(db: Session, today: date | None = None) -> int:
    """Mark available jobs expired after their application deadline has passed."""
    today = today or datetime.now(timezone.utc).date()
    expired_jobs = (
        db.query(Job)
        .filter(
            Job.status.in_([JobStatus.AVAILABLE, JobStatus.UNKNOWN]),
            Job.expires_at.isnot(None),
            Job.expires_at < today,
        )
        .all()
    )
    for job in expired_jobs:
        job.status = JobStatus.EXPIRED
        db.add(JobStatusHistory(
            job_id=job.id,
            status=JobStatus.EXPIRED,
            source="deadline",
            confidence=1.0,
            note=f"Application deadline passed on {job.expires_at.isoformat()}",
        ))
    db.commit()
    return len(expired_jobs)


def available_job_filters() -> list:
    """Conditions for listings that are still open to applications."""
    today = datetime.now(timezone.utc).date()
    return [
        Job.status == JobStatus.AVAILABLE,
        or_(Job.expires_at.is_(None), Job.expires_at >= today),
    ]


def update_job_status(db: Session, job_id: uuid.UUID, status: JobStatus, source: str | None, confidence: float | None, note: str | None) -> Job:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise ValueError("Job not found")
    if status == JobStatus.AVAILABLE and job.expires_at and job.expires_at < datetime.now(timezone.utc).date():
        status = JobStatus.EXPIRED
    job.status = status
    db.add(job)
    db.add(JobStatusHistory(job_id=job.id, status=status, source=source, confidence=confidence, note=note))
    db.commit()
    db.refresh(job)
    return job


def search_jobs(
    db: Session,
    query: str | None = None,
    country: str | None = None,
    city: str | None = None,
    remote: bool | None = None,
    employment_type: str | None = None,
    status: JobStatus = JobStatus.AVAILABLE,
    skills: list[str] | None = None,
    page: int = 1,
    limit: int = 20,
) -> tuple[list[Job], int]:
    filters = available_job_filters() if status == JobStatus.AVAILABLE else [Job.status == status]
    q = db.query(Job).options(joinedload(Job.skill_links).joinedload(JobSkill.skill)).filter(*filters)

    if query:
        like = f"%{query.lower()}%"
        q = q.filter(func.lower(Job.title).like(like) | func.lower(func.coalesce(Job.company, "")).like(like))
    if country:
        q = q.filter(func.lower(Job.country) == country.lower())
    if city:
        q = q.filter(func.lower(Job.city) == city.lower())
    if remote is not None:
        q = q.filter(Job.remote == remote)
    if employment_type:
        q = q.filter(func.lower(Job.employment_type) == employment_type.lower())
    if skills:
        q = q.join(JobSkill).join(Skill).filter(func.lower(Skill.name).in_([s.lower() for s in skills])).distinct()

    total = q.count()
    jobs = q.order_by(Job.posted_at.desc().nullslast()).offset((page - 1) * limit).limit(limit).all()
    return jobs, total


def market_insights(db: Session, country: str | None = None) -> dict:
    """Real DB aggregates only - no forecasting, per product decision."""
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)

    # Base filter for available jobs, optionally scoped to a country
    avail_filters = available_job_filters()
    if country and country != "All Africa":
        avail_filters.append(Job.country == country)

    jobs_added = db.query(Job).filter(Job.created_at >= week_ago, *avail_filters).count()
    country_filters = [Job.country == country] if country and country != "All Africa" else []
    jobs_removed = (
        db.query(JobStatusHistory)
        .join(Job, Job.id == JobStatusHistory.job_id)
        .filter(
            JobStatusHistory.status == JobStatus.REMOVED,
            JobStatusHistory.timestamp >= week_ago,
            *country_filters,
        )
        .count()
    )
    total_available = db.query(Job).filter(*avail_filters).count()
    remote_count = db.query(Job).filter(*avail_filters, Job.remote.is_(True)).count()
    remote_pct = round((remote_count / total_available) * 100) if total_available else 0

    top_countries = (
        db.query(Job.country, func.count(Job.id).label("cnt"))
        .filter(*available_job_filters(), Job.country.isnot(None))
        .group_by(Job.country)
        .order_by(func.count(Job.id).desc())
        .limit(10)
        .all()
    )
    top_skills = (
        db.query(Skill.name, func.count(JobSkill.id).label("cnt"))
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .filter(*avail_filters)
        .group_by(Skill.name)
        .order_by(func.count(JobSkill.id).desc())
        .limit(10)
        .all()
    )

    return {
        "jobs_added_this_week": jobs_added,
        "jobs_removed_this_week": jobs_removed,
        "total_available_jobs": total_available,
        "remote_count": remote_count,
        "remote_pct": remote_pct,
        "top_countries": [{"country": c, "count": n} for c, n in top_countries],
        "top_skills": [{"skill": s, "count": n} for s, n in top_skills],
    }
