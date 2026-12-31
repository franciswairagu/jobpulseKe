import datetime

import pandas as pd

from app.models.skill import Skill, UserSkill
from app.models.user import EmailJobAlert, Profile, User
from app.services import email_alert_service
from app.services.job_service import ingest_jobs_from_dataframe


def test_new_relevant_jobs_are_emailed_to_opted_in_user(db_session, monkeypatch):
    monkeypatch.setattr(email_alert_service.settings, "SMTP_HOST", "smtp.example.com", raising=False)
    monkeypatch.setattr(email_alert_service.settings, "SMTP_FROM", "alerts@example.com", raising=False)
    monkeypatch.setattr(email_alert_service.settings, "SMTP_USERNAME", "", raising=False)
    monkeypatch.setattr(email_alert_service.settings, "SMTP_PASSWORD", "", raising=False)
    sent = []
    monkeypatch.setattr(email_alert_service, "_send_email", lambda *args: sent.append(args))

    user = User(email="candidate@example.com", hashed_password="oauth-only")
    db_session.add(user)
    db_session.flush()
    db_session.add(Profile(user_id=user.id, name="Ada", career_interest="Data Analyst"))
    db_session.add(EmailJobAlert(user_id=user.id, enabled=True))

    skill = Skill(name="python")
    db_session.add(skill)
    db_session.flush()
    db_session.add(UserSkill(user_id=user.id, skill_id=skill.id))
    db_session.commit()

    result = ingest_jobs_from_dataframe(
        db_session,
        pd.DataFrame([{
            "job_id": "candidate-match",
            "source": "test",
            "source_job_id": "candidate-match",
            "job_title": "Data Analyst",
            "company": "Example Co",
            "job_description": "Python and SQL experience required.",
            "country": "Kenya",
            "work_mode": "Remote",
            "date_posted": datetime.date.today().isoformat(),
            "vacancy_url": "https://example.com/jobs/1",
        }]),
    )

    sent_count = email_alert_service.send_job_alerts_for_new_jobs(
        db_session,
        result["created_job_ids"],
    )

    assert sent_count == 1
    assert len(sent) == 1
    assert sent[0][0] == "candidate@example.com"
    assert "Data Analyst" in sent[0][2]
