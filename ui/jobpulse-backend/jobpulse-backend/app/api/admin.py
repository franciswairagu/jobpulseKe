import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_admin_user
from app.api.jobs import _to_job_out
from app.database import get_db
from app.models.enums import JobStatus
from app.models.job import Job, JobSkill
from app.models.user import User
from app.schemas.job import JobOut, JobStatusUpdate
from app.services import job_service

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
def admin_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin_user),
):
    status_counts = {
        row.status.value: row.count
        for row in db.query(Job.status, func.count(Job.id).label("count"))
        .group_by(Job.status)
        .all()
    }
    source_counts = [
        {"source": row.source, "count": row.count}
        for row in db.query(Job.source, func.count(Job.id).label("count"))
        .group_by(Job.source)
        .order_by(func.count(Job.id).desc(), Job.source.asc())
        .limit(8)
        .all()
    ]

    return {
        "total_users": db.query(User).count(),
        "active_users": db.query(User).filter(User.is_active.is_(True)).count(),
        "total_jobs": sum(status_counts.values()),
        "available_jobs": status_counts.get(JobStatus.AVAILABLE.value, 0),
        "source_count": db.query(func.count(func.distinct(Job.source))).scalar() or 0,
        "status_counts": status_counts,
        "source_counts": source_counts,
    }


@router.get("/jobs")
def admin_jobs(
    q: str | None = Query(None, max_length=200),
    status_filter: JobStatus | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    limit: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin_user),
):
    query = db.query(Job).options(joinedload(Job.skill_links).joinedload(JobSkill.skill))
    if status_filter is not None:
        query = query.filter(Job.status == status_filter)
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        query = query.filter(
            or_(
                func.lower(Job.title).like(term),
                func.lower(func.coalesce(Job.company, "")).like(term),
                func.lower(Job.source).like(term),
                func.lower(func.coalesce(Job.country, "")).like(term),
            )
        )

    total = query.count()
    jobs = (
        query.order_by(Job.created_at.desc(), Job.title.asc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {
        "jobs": [_to_job_out(job) for job in jobs],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.patch("/jobs/{job_id}/status", response_model=JobOut)
def admin_update_job_status(
    job_id: uuid.UUID,
    payload: JobStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    try:
        job_status = JobStatus(payload.status)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_STATUS", "message": "Invalid job status.", "details": {}}},
        )

    try:
        job = job_service.update_job_status(
            db,
            job_id,
            job_status,
            source="admin",
            confidence=None,
            note=payload.note or "Admin status update",
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "JOB_NOT_FOUND", "message": "Job not found.", "details": {}}},
        )
    return _to_job_out(job)
