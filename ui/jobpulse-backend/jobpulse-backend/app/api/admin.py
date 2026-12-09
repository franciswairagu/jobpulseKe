import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import extract, func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_admin_user
from app.api.jobs import _to_job_out
from app.database import get_db
from app.models.enums import JobStatus
from app.models.job import Job, JobSkill
from app.models.skill import Skill
from app.models.user import Profile, User, UserLoginActivity
from app.schemas.job import JobOut, JobStatusUpdate
from app.services import job_service

router = APIRouter(prefix="/api/admin", tags=["admin"])
RECENT_SIGN_IN_DAYS = 30


def _quarterly_counts(db: Session, timestamp_column, start: date, end: date) -> dict[tuple[int, int], int]:
    year = extract("year", timestamp_column)
    month = extract("month", timestamp_column)
    rows = (
        db.query(year.label("year"), month.label("month"), func.count(Job.id).label("count"))
        .filter(timestamp_column >= start, timestamp_column < end)
        .group_by(year, month)
        .all()
    )
    return {
        (int(row.year), (int(row.month) - 1) // 3 + 1): row.count
        for row in rows
    }


def _quarter_periods(today: date, count: int) -> list[dict]:
    current_quarter_start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)
    last_complete_day = current_quarter_start - timedelta(days=1)
    last_complete_month_index = last_complete_day.year * 12 + ((last_complete_day.month - 1) // 3) * 3

    periods = []
    for offset in reversed(range(count)):
        month_index = last_complete_month_index - (3 * offset)
        year, month_zero_based = divmod(month_index, 12)
        month = month_zero_based + 1
        quarter = (month - 1) // 3 + 1
        start = date(year, month, 1)
        end_index = month_index + 3
        end_year, end_month_zero_based = divmod(end_index, 12)
        end = date(end_year, end_month_zero_based + 1, 1)
        periods.append({
            "label": f"Q{quarter} {year}",
            "year": year,
            "quarter": quarter,
            "start": start,
            "end": end,
            "posted_count": 0,
            "discovered_count": 0,
        })
    return periods


def _quarterly_skill_counts(db: Session, skill_ids: list[uuid.UUID], start: date, end: date):
    if not skill_ids:
        return []

    year = extract("year", Job.posted_at)
    month = extract("month", Job.posted_at)
    return (
        db.query(
            JobSkill.skill_id.label("skill_id"),
            year.label("year"),
            month.label("month"),
            func.count(func.distinct(Job.id)).label("job_count"),
        )
        .join(Job, Job.id == JobSkill.job_id)
        .filter(
            JobSkill.skill_id.in_(skill_ids),
            Job.posted_at >= start,
            Job.posted_at < end,
        )
        .group_by(JobSkill.skill_id, year, month)
        .all()
    )


def _quarterly_role_counts(db: Session, role_keys: list[str], start: date, end: date):
    if not role_keys:
        return []

    title_key = func.lower(func.trim(Job.title))
    year = extract("year", Job.posted_at)
    month = extract("month", Job.posted_at)
    return (
        db.query(
            title_key.label("role_key"),
            year.label("year"),
            month.label("month"),
            func.count(Job.id).label("job_count"),
        )
        .filter(
            title_key.in_(role_keys),
            Job.posted_at >= start,
            Job.posted_at < end,
        )
        .group_by(title_key, year, month)
        .all()
    )


@router.get("/overview")
def admin_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin_user),
):
    job_service.mark_expired_jobs(db)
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
        "enabled_users": db.query(User).filter(User.is_active.is_(True)).count(),
        "recent_users_30d": (
            db.query(func.count(User.id))
            .join(UserLoginActivity, UserLoginActivity.user_id == User.id)
            .filter(
                UserLoginActivity.last_login_at
                >= datetime.now(timezone.utc) - timedelta(days=RECENT_SIGN_IN_DAYS)
            )
            .scalar()
            or 0
        ),
        "total_jobs": sum(status_counts.values()),
        "available_jobs": status_counts.get(JobStatus.AVAILABLE.value, 0),
        "source_count": db.query(func.count(func.distinct(Job.source))).scalar() or 0,
        "status_counts": status_counts,
        "source_counts": source_counts,
    }


@router.get("/market-series")
def admin_market_series(
    quarters: int = Query(12, ge=4, le=20),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin_user),
):
    """Return observed quarterly job, skill, and exact-title demand series."""
    today = datetime.now(timezone.utc).date()
    periods = _quarter_periods(today, quarters)
    start_date = periods[0]["start"]
    end_date = periods[-1]["end"]
    start_timestamp = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    end_timestamp = datetime.combine(end_date, time.min, tzinfo=timezone.utc)

    posted_counts = _quarterly_counts(db, Job.posted_at, start_date, end_date)
    discovered_counts = _quarterly_counts(db, Job.created_at, start_timestamp, end_timestamp)
    for period in periods:
        key = (period["year"], period["quarter"])
        period["posted_count"] = posted_counts.get(key, 0)
        period["discovered_count"] = discovered_counts.get(key, 0)

    top_skills = (
        db.query(
            Skill.id.label("id"),
            Skill.name.label("name"),
            func.count(func.distinct(Job.id)).label("total_jobs"),
        )
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .filter(Job.posted_at >= start_date, Job.posted_at < end_date)
        .group_by(Skill.id, Skill.name)
        .order_by(func.count(func.distinct(Job.id)).desc(), Skill.name.asc())
        .limit(8)
        .all()
    )
    skill_rows = _quarterly_skill_counts(
        db,
        [skill.id for skill in top_skills],
        start_date,
        end_date,
    )
    skill_counts = {
        (row.skill_id, int(row.year), (int(row.month) - 1) // 3 + 1): row.job_count
        for row in skill_rows
    }
    quarter_posted_counts = {
        (period["year"], period["quarter"]): period["posted_count"]
        for period in periods
    }
    skills = []
    for skill in top_skills:
        points = []
        for period in periods:
            period_key = (period["year"], period["quarter"])
            job_count = skill_counts.get((skill.id, *period_key), 0)
            posted_count = quarter_posted_counts[period_key]
            points.append({
                "label": period["label"],
                "job_count": job_count,
                "demand_pct": round(job_count * 100 / posted_count, 1) if posted_count else 0,
            })
        skills.append({
            "name": skill.name,
            "total_jobs": skill.total_jobs,
            "points": points,
        })

    role_key = func.lower(func.trim(Job.title))
    top_roles = (
        db.query(
            role_key.label("role_key"),
            func.min(func.trim(Job.title)).label("name"),
            func.count(Job.id).label("total_jobs"),
        )
        .filter(
            Job.title.isnot(None),
            role_key != "",
            Job.posted_at >= start_date,
            Job.posted_at < end_date,
        )
        .group_by(role_key)
        .order_by(func.count(Job.id).desc(), role_key.asc())
        .limit(8)
        .all()
    )
    role_rows = _quarterly_role_counts(
        db,
        [role.role_key for role in top_roles],
        start_date,
        end_date,
    )
    role_counts = {
        (row.role_key, int(row.year), (int(row.month) - 1) // 3 + 1): row.job_count
        for row in role_rows
    }
    roles = []
    for role in top_roles:
        points = []
        for period in periods:
            period_key = (period["year"], period["quarter"])
            job_count = role_counts.get((role.role_key, *period_key), 0)
            posted_count = quarter_posted_counts[period_key]
            points.append({
                "label": period["label"],
                "job_count": job_count,
                "demand_pct": round(job_count * 100 / posted_count, 1) if posted_count else 0,
            })
        roles.append({
            "name": role.name,
            "total_jobs": role.total_jobs,
            "points": points,
        })

    total_jobs = db.query(func.count(Job.id)).scalar() or 0
    dated_jobs = db.query(func.count(Job.id)).filter(Job.posted_at.isnot(None)).scalar() or 0
    return {
        "quarters": periods,
        "skills": skills,
        "roles": roles,
        "quarter_count": quarters,
        "completed_through": periods[-1]["end"] - timedelta(days=1),
        "posted_date_coverage": {
            "dated_jobs": dated_jobs,
            "missing_posted_at": total_jobs - dated_jobs,
            "coverage_pct": round(dated_jobs * 100 / total_jobs, 1) if total_jobs else 0,
        },
        "series_definitions": {
            "posted_count": "Listings grouped by their source posting date (posted_at), across all statuses.",
            "discovered_count": "Listings grouped by the JobPulse record timestamp (created_at), across all statuses.",
            "skill_demand_pct": "Distinct postings with the skill divided by all postings with a posting date in that quarter.",
            "role_demand_pct": "Postings with the exact job title divided by all postings with a posting date in that quarter. Title matching is case-insensitive and trims surrounding whitespace.",
        },
    }


@router.get("/users")
def admin_users(
    q: str | None = Query(None, max_length=200),
    activity: Literal["enabled", "recent", "all"] = "enabled",
    page: int = Query(1, ge=1),
    limit: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin_user),
):
    query = (
        db.query(User, Profile.name, UserLoginActivity.last_login_at)
        .outerjoin(Profile, Profile.user_id == User.id)
        .outerjoin(UserLoginActivity, UserLoginActivity.user_id == User.id)
    )
    if activity == "enabled":
        query = query.filter(User.is_active.is_(True))
    elif activity == "recent":
        query = query.filter(
            UserLoginActivity.last_login_at
            >= datetime.now(timezone.utc) - timedelta(days=RECENT_SIGN_IN_DAYS)
        )
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        query = query.filter(
            or_(
                func.lower(User.email).like(term),
                func.lower(func.coalesce(Profile.name, "")).like(term),
            )
        )

    total = query.count()
    rows = (
        query.order_by(
            UserLoginActivity.last_login_at.desc().nullslast(),
            User.created_at.desc(),
            User.email.asc(),
        )
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {
        "users": [
            {
                "id": user.id,
                "email": user.email,
                "name": name,
                "is_active": user.is_active,
                "created_at": user.created_at,
                "last_login_at": last_login_at,
            }
            for user, name, last_login_at in rows
        ],
        "total": total,
        "page": page,
        "limit": limit,
        "activity": activity,
        "recent_sign_in_days": RECENT_SIGN_IN_DAYS,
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
    job_service.mark_expired_jobs(db)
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
