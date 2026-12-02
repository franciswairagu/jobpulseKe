import pandas as pd

from app.core.config import get_settings
from app.models.enums import JobStatus
from app.models.job import Job, JobStatusHistory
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
    response = client.get("/api/admin/overview", headers=auth_headers("user@example.com"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ADMIN_REQUIRED"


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
    assert overview.json()["active_users"] == 1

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
