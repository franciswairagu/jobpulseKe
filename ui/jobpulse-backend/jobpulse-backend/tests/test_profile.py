from app.core.storage import LocalStorageBackend
from app.api import profile as profile_api
import app.api.cv as cv_api


def test_profile_can_be_viewed_and_updated(client, auth_headers):
    headers = auth_headers()

    response = client.get("/api/profile", headers=headers)
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"

    updated = client.patch(
        "/api/profile",
        headers=headers,
        json={
            "name": "Ada Lovelace",
            "country": "Kenya",
            "career_interest": "Data Engineering",
            "years_experience": 4,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Ada Lovelace"
    assert updated.json()["country"] == "Kenya"
    assert updated.json()["years_experience"] == 4


def test_profile_rejects_invalid_experience(client, auth_headers):
    response = client.patch(
        "/api/profile",
        headers=auth_headers(),
        json={"years_experience": 71},
    )

    assert response.status_code == 422


def test_profile_can_opt_in_to_email_job_alerts(client, auth_headers, monkeypatch):
    monkeypatch.setattr(profile_api.settings, "SMTP_HOST", "smtp.example.com", raising=False)
    monkeypatch.setattr(profile_api.settings, "SMTP_FROM", "alerts@example.com", raising=False)
    monkeypatch.setattr(profile_api.settings, "SMTP_USERNAME", "", raising=False)
    monkeypatch.setattr(profile_api.settings, "SMTP_PASSWORD", "", raising=False)
    headers = auth_headers()

    before = client.get("/api/profile", headers=headers)
    assert before.status_code == 200
    assert before.json()["email_job_alerts_enabled"] is False
    assert before.json()["email_job_alerts_available"] is True

    updated = client.patch(
        "/api/profile",
        headers=headers,
        json={"email_job_alerts_enabled": True},
    )
    assert updated.status_code == 200
    assert updated.json()["email_job_alerts_enabled"] is True
    assert updated.json()["email"] == "user@example.com"


def test_profile_cannot_enable_email_alerts_without_smtp(client, auth_headers, monkeypatch):
    monkeypatch.setattr(profile_api.settings, "SMTP_HOST", "", raising=False)
    monkeypatch.setattr(profile_api.settings, "SMTP_FROM", "", raising=False)

    response = client.patch(
        "/api/profile",
        headers=auth_headers(),
        json={"email_job_alerts_enabled": True},
    )

    assert response.status_code == 503


def test_saved_cv_can_be_downloaded_only_by_its_owner(client, auth_headers, monkeypatch, tmp_path):
    storage = LocalStorageBackend(str(tmp_path / "cvs"))
    monkeypatch.setattr(cv_api, "get_storage_backend", lambda: storage)
    owner_headers = auth_headers("owner@example.com")
    content = b"%PDF-1.4 test document"

    upload = client.post(
        "/api/cv/upload",
        headers=owner_headers,
        files={"file": ("resume.pdf", content, "application/pdf")},
    )

    assert upload.status_code == 201
    resume_id = upload.json()["resume_id"]
    latest = client.get("/api/cv/latest", headers=owner_headers)
    assert latest.status_code == 200
    assert latest.json()["resume_id"] == resume_id
    assert latest.json()["original_filename"] == "resume.pdf"

    downloaded = client.get(f"/api/cv/{resume_id}/file", headers=owner_headers)
    assert downloaded.status_code == 200
    assert downloaded.content == content

    other_user = client.get(
        f"/api/cv/{resume_id}/file",
        headers=auth_headers("other@example.com"),
    )
    assert other_user.status_code == 403
