from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database import get_db
from app.models.resume import Resume
from app.models.user import EmailJobAlert, Profile, User
from app.schemas.profile import ProfileOut, ProfileUpdate, ResumeProfileOut

router = APIRouter(prefix="/api/profile", tags=["profile"])
settings = get_settings()


@router.get("", response_model=ProfileOut)
def get_profile(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile = current_user.profile
    email_alert = db.get(EmailJobAlert, current_user.id)
    latest = (
        db.query(Resume)
        .filter(Resume.user_id == current_user.id)
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
        .first()
    )
    return ProfileOut(
        id=current_user.id,
        email=current_user.email,
        name=profile.name if profile else None,
        country=profile.country if profile else None,
        city=profile.city if profile else None,
        career_interest=profile.career_interest if profile else None,
        years_experience=profile.years_experience if profile else None,
        preferred_work_mode=profile.preferred_work_mode if profile else None,
        email_job_alerts_enabled=email_alert.enabled if email_alert else False,
        email_job_alerts_available=settings.EMAIL_ALERTS_CONFIGURED,
        latest_resume=(
            ResumeProfileOut(
                resume_id=latest.id,
                original_filename=latest.original_filename,
                status=latest.status.value,
                uploaded_at=latest.uploaded_at,
                available=bool(latest.storage_key),
            )
            if latest
            else None
        ),
    )


@router.patch("", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.email_job_alerts_enabled is True and not settings.EMAIL_ALERTS_CONFIGURED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email job alerts are not configured.",
        )

    profile = current_user.profile
    if profile is None:
        profile = Profile(user_id=current_user.id)
        current_user.profile = profile
        db.add(profile)

    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "email_job_alerts_enabled":
            continue
        setattr(profile, field, value)

    if payload.email_job_alerts_enabled is not None:
        email_alert = db.get(EmailJobAlert, current_user.id)
        if email_alert is None:
            email_alert = EmailJobAlert(user_id=current_user.id)
            db.add(email_alert)
        email_alert.enabled = payload.email_job_alerts_enabled

    db.commit()
    db.refresh(current_user)
    return get_profile(db, current_user)
