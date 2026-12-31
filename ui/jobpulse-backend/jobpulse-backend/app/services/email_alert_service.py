from __future__ import annotations

import html
import logging
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from urllib.parse import urlparse

from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.ml.adapters.recommendation import RecommendationEngine
from app.models.resume import Resume
from app.recommender.models import JobRecommendation
from app.models.user import EmailJobAlert, User
from app.services.recommendation_service import (
    build_candidate_profile,
    db_jobs_to_recommender_jobs,
)

logger = logging.getLogger(__name__)
settings = get_settings()


def _send_email(recipient: str, subject: str, text_body: str, html_body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM
    message["To"] = recipient
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    smtp_class = smtplib.SMTP_SSL if settings.SMTP_USE_SSL else smtplib.SMTP
    with smtp_class(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
        if not settings.SMTP_USE_SSL:
            smtp.starttls(context=ssl.create_default_context())
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        smtp.send_message(message)


def _has_role_match(career_interest: str | None, title: str) -> bool:
    role = (career_interest or "").strip().casefold()
    return bool(role and role in title.casefold())


def _safe_job_url(value: str) -> str | None:
    parsed = urlparse(value)
    return value if parsed.scheme in {"http", "https"} and parsed.netloc else None


def _build_email(
    jobs: list[JobRecommendation],
    recipient_name: str | None,
) -> tuple[str, str, str]:
    greeting = f"Hi {recipient_name}," if recipient_name else "Hi,"
    text_lines = [greeting, "", "New jobs matching your profile are available:"]
    html_jobs = []
    for recommendation in jobs:
        job = recommendation.job
        location = ", ".join(part for part in (job.country, job.work_mode) if part)
        details = f"{job.company} | {location}" if location else job.company
        text_lines.append(f"- {job.title} at {details}")
        if job.vacancy_url:
            text_lines.append(f"  {job.vacancy_url}")

        title = html.escape(job.title)
        company = html.escape(details or "Company not listed")
        url = _safe_job_url(job.vacancy_url)
        link = (
            f'<a href="{html.escape(url, quote=True)}">View job</a>'
            if url
            else ""
        )
        html_jobs.append(
            f"<li><strong>{title}</strong> - {company} {link}</li>"
        )

    text_lines.extend(["", "You can turn off job alerts from your JobPulse profile."])
    html_body = (
        f"<p>{html.escape(greeting)}</p>"
        "<p>New jobs matching your profile are available:</p>"
        f"<ul>{''.join(html_jobs)}</ul>"
        "<p>You can turn off job alerts from your JobPulse profile.</p>"
    )
    return "New jobs matching your JobPulse profile", "\n".join(text_lines), html_body


def send_job_alerts_for_new_jobs(db: Session, job_ids: list[str]) -> int:
    if not job_ids:
        return 0
    if not settings.EMAIL_ALERTS_CONFIGURED:
        logger.error("Cannot send job alerts: SMTP email delivery is not configured")
        return 0

    try:
        parsed_ids = [uuid.UUID(job_id) for job_id in job_ids]
    except ValueError:
        logger.exception("Skipping job alerts because an ingested job ID was invalid")
        return 0

    jobs = db_jobs_to_recommender_jobs(db, job_ids=parsed_ids)
    if not jobs:
        return 0

    subscriptions = (
        db.query(EmailJobAlert)
        .options(joinedload(EmailJobAlert.user))
        .filter(EmailJobAlert.enabled.is_(True))
        .all()
    )
    sent = 0
    engine = RecommendationEngine()
    for subscription in subscriptions:
        user: User = subscription.user
        if not user or not user.is_active:
            continue
        latest_resume = (
            db.query(Resume)
            .filter(Resume.user_id == user.id)
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .first()
        )
        candidate = build_candidate_profile(
            db,
            user,
            latest_resume.analysis if latest_resume else None,
        )
        recommendations = engine.recommend(candidate, jobs, top_k=len(jobs)).jobs
        matches = [
            recommendation
            for recommendation in recommendations
            if recommendation.matched_skills
            or _has_role_match(
                candidate.preferred_roles[0] if candidate.preferred_roles else None,
                recommendation.job.title,
            )
        ][:10]
        if not matches:
            continue

        subject, text_body, html_body = _build_email(matches, user.profile.name if user.profile else None)
        try:
            _send_email(user.email, subject, text_body, html_body)
        except (OSError, smtplib.SMTPException):
            logger.exception("Failed to send job alert to user %s", user.id)
            continue
        sent += 1
    return sent
