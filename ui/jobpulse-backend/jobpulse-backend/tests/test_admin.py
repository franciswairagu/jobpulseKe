from datetime import date, datetime, time, timedelta, timezone

import pandas as pd

from app.core.config import get_settings
from app.models.enums import JobStatus
from app.models.job import Job, JobSkill, JobStatusHistory
from app.models.skill import Skill
from app.models.user import User, UserLoginActivity
from app.services.job_service import ingest_jobs_from_dataframe


def _job_row(source_job_id="admin-job-1", **overrides):
    row = {
        "job_id": source_job_id,
        "source": "myjobmag",
        "source_job_id": source_job_id,
        "job_title": "Backend Engineer",
        "company": "Acme Kenya",
        "job_description": "Python and PostgreSQL",
        "location": "Nairobi",
        "country": "Kenya",
        "work_mode": "Hybrid",
        "remote_eligible": 0,
        "employment_type": "Full-time",
        "date_posted": "2026-08-20",
        "vacancy_url": "https://example.com/job",
    }
    row.update(overrides)
    return row


def test_admin_routes_require_allowlisted_authenticated_user(client, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])

    assert client.get("/api/admin/overview").status_code == 401
    assert client.get("/api/admin/market-series").status_code == 401
    assert client.get("/api/admin/users").status_code == 401
    headers = auth_headers("user@example.com")
    response = client.get("/api/admin/overview", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ADMIN_REQUIRED"

    assert client.get(
        "/api/admin/market-series",
        headers=headers,
    ).status_code == 403


def test_admin_overview_and_jobs_include_operational_data(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])
    ingest_jobs_from_dataframe(db_session, pd.DataFrame([
        _job_row(),
        _job_row("admin-job-2", job_title="Data Engineer", source="jobberman"),
    ]))
    headers = auth_headers("admin@example.com")

    profile = client.get("/api/auth/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["is_admin"] is True

    overview = client.get("/api/admin/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["total_jobs"] == 2
    assert overview.json()["available_jobs"] == 2
    assert overview.json()["source_count"] == 2
    assert overview.json()["enabled_users"] == 1
    assert overview.json()["recent_users_30d"] == 0

    jobs = client.get("/api/admin/jobs?q=data&status=AVAILABLE", headers=headers)
    assert jobs.status_code == 200
    assert jobs.json()["total"] == 1
    assert jobs.json()["jobs"][0]["title"] == "Data Engineer"


def test_admin_can_update_job_status_and_record_history(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])
    ingest_jobs_from_dataframe(db_session, pd.DataFrame([_job_row()]))
    job = db_session.query(Job).first()

    response = client.patch(
        f"/api/admin/jobs/{job.id}/status",
        json={"status": "REMOVED"},
        headers=auth_headers("admin@example.com"),
    )

    assert response.status_code == 200
    assert response.json()["status"] == JobStatus.REMOVED.value
    history = (
        db_session.query(JobStatusHistory)
        .filter(JobStatusHistory.job_id == job.id, JobStatusHistory.source == "admin")
        .one()
    )
    assert history.status == JobStatus.REMOVED
    assert history.source == "admin"


def test_admin_allowlist_is_case_insensitive(client, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["ADMIN@example.com"])
    response = client.get("/api/admin/overview", headers=auth_headers("admin@example.com"))
    assert response.status_code == 200


def test_regular_user_cannot_run_manual_job_operations(client, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])
    headers = auth_headers("user@example.com")

    ingest = client.post("/api/jobs/ingest", headers=headers)
    maintenance = client.post("/api/jobs/maintenance/mark-stale", headers=headers)

    assert ingest.status_code == 403
    assert maintenance.status_code == 403


def test_admin_market_series_uses_posted_and_discovered_dates(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])
    today = datetime.now(timezone.utc).date()
    current_quarter_start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)
    target_quarter_end = current_quarter_start
    target_quarter_start = date(
        (target_quarter_end - timedelta(days=1)).year,
        (((target_quarter_end - timedelta(days=1)).month - 1) // 3) * 3 + 1,
        1,
    )
    in_range_created_at = datetime.combine(target_quarter_start, time(12), timezone.utc)
    jobs = [
        Job(
            title="Posted listing one",
            source="test",
            source_job_id="dated-1",
            status=JobStatus.AVAILABLE,
            posted_at=target_quarter_start + timedelta(days=2),
            created_at=in_range_created_at,
        ),
        Job(
            title="Posted listing two",
            source="test",
            source_job_id="dated-2",
            status=JobStatus.REMOVED,
            posted_at=target_quarter_start + timedelta(days=12),
            created_at=in_range_created_at,
        ),
        Job(
            title="Undated listing",
            source="test",
            source_job_id="undated",
            status=JobStatus.AVAILABLE,
            posted_at=None,
            created_at=in_range_created_at,
        ),
    ]
    db_session.add_all(jobs)
    python_skill = Skill(name="Python")
    sql_skill = Skill(name="SQL")
    db_session.add_all([python_skill, sql_skill])
    db_session.flush()
    db_session.add_all([
        JobSkill(job_id=jobs[0].id, skill_id=python_skill.id),
        JobSkill(job_id=jobs[1].id, skill_id=python_skill.id),
        JobSkill(job_id=jobs[0].id, skill_id=sql_skill.id),
        JobSkill(job_id=jobs[2].id, skill_id=sql_skill.id),
    ])
    db_session.commit()

    response = client.get(
        "/api/admin/market-series?quarters=12",
        headers=auth_headers("admin@example.com"),
    )

    assert response.status_code == 200
    payload = response.json()
    target = next(
        point
        for point in payload["quarters"]
        if point["label"] == f"Q{(target_quarter_start.month - 1) // 3 + 1} {target_quarter_start.year}"
    )
    assert target["posted_count"] == 2
    assert target["discovered_count"] == 3
    assert payload["posted_date_coverage"] == {
        "dated_jobs": 2,
        "missing_posted_at": 1,
        "coverage_pct": 66.7,
    }
    skills = {skill["name"]: skill for skill in payload["skills"]}
    python_point = next(point for point in skills["Python"]["points"] if point["label"] == target["label"])
    sql_point = next(point for point in skills["SQL"]["points"] if point["label"] == target["label"])
    zero_posting_quarter = next(point for point in skills["Python"]["points"] if point["label"] != target["label"])
    assert skills["Python"]["total_jobs"] == 2
    assert python_point == {"label": target["label"], "job_count": 2, "demand_pct": 100.0}
    assert sql_point == {"label": target["label"], "job_count": 1, "demand_pct": 50.0}
    assert zero_posting_quarter["demand_pct"] == 0


def test_admin_market_series_tracks_exact_role_titles(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])
    today = datetime.now(timezone.utc).date()
    current_quarter_start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)
    last_quarter_end = current_quarter_start
    last_quarter_start = date(
        (last_quarter_end - timedelta(days=1)).year,
        (((last_quarter_end - timedelta(days=1)).month - 1) // 3) * 3 + 1,
        1,
    )
    db_session.add_all([
        Job(
            title=title,
            source="test",
            source_job_id=source_job_id,
            status=JobStatus.AVAILABLE,
            posted_at=last_quarter_start + timedelta(days=day),
        )
        for title, source_job_id, day in [
            ("Data Engineer", "data-engineer-1", 1),
            ("Data Engineer ", "data-engineer-2", 2),
            ("Senior Data Engineer", "senior-data-engineer", 3),
        ]
    ])
    db_session.commit()

    response = client.get(
        "/api/admin/market-series?quarters=12",
        headers=auth_headers("admin@example.com"),
    )

    assert response.status_code == 200
    payload = response.json()
    roles = {role["name"]: role for role in payload["roles"]}
    assert set(roles) == {"Data Engineer", "Senior Data Engineer"}
    quarter_label = f"Q{(last_quarter_start.month - 1) // 3 + 1} {last_quarter_start.year}"
    data_engineer_point = next(point for point in roles["Data Engineer"]["points"] if point["label"] == quarter_label)
    senior_data_engineer_point = next(
        point for point in roles["Senior Data Engineer"]["points"] if point["label"] == quarter_label
    )
    zero_posting_quarter = next(
        point for point in roles["Data Engineer"]["points"] if point["label"] != quarter_label
    )
    assert data_engineer_point == {"label": quarter_label, "job_count": 2, "demand_pct": 66.7}
    assert senior_data_engineer_point == {"label": quarter_label, "job_count": 1, "demand_pct": 33.3}
    assert zero_posting_quarter["demand_pct"] == 0


def test_admin_users_distinguishes_enabled_and_recent_signins(client, db_session, auth_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", ["admin@example.com"])
    now = datetime.now(timezone.utc)
    recent = User(email="recent@example.com", hashed_password="oauth-only", is_active=True)
    older = User(email="older@example.com", hashed_password="oauth-only", is_active=True)
    disabled = User(email="disabled@example.com", hashed_password="oauth-only", is_active=False)
    db_session.add_all([recent, older, disabled])
    db_session.flush()
    db_session.add_all([
        UserLoginActivity(user_id=recent.id, last_login_at=now - timedelta(days=2)),
        UserLoginActivity(user_id=older.id, last_login_at=now - timedelta(days=45)),
        UserLoginActivity(user_id=disabled.id, last_login_at=now - timedelta(days=1)),
    ])
    db_session.commit()
    headers = auth_headers("admin@example.com")

    enabled = client.get("/api/admin/users?activity=enabled", headers=headers)
    signed_in_recently = client.get("/api/admin/users?activity=recent", headers=headers)
    overview = client.get("/api/admin/overview", headers=headers)

    assert enabled.status_code == 200
    assert enabled.json()["total"] == 3
    assert {user["email"] for user in enabled.json()["users"]} == {
        "admin@example.com",
        "recent@example.com",
        "older@example.com",
    }
    assert signed_in_recently.status_code == 200
    assert {user["email"] for user in signed_in_recently.json()["users"]} == {
        "recent@example.com",
        "disabled@example.com",
    }
    assert signed_in_recently.json()["recent_sign_in_days"] == 30
    assert overview.json()["recent_users_30d"] == 2
    assert overview.json()["enabled_users"] == 3
