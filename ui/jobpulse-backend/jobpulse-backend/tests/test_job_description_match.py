from app.models.enums import ResumeStatus
from app.models.resume import Resume, ResumeAnalysis
from app.models.user import User


def _add_completed_cv(db_session, user_id, skills):
    resume = Resume(
        user_id=user_id,
        original_filename="resume.pdf",
        status=ResumeStatus.COMPLETED,
        stage="COMPLETED",
        progress=100,
    )
    db_session.add(resume)
    db_session.flush()
    db_session.add(ResumeAnalysis(
        resume_id=resume.id,
        skills_found=skills,
        years_experience=4,
        education=[],
        certifications=[],
        strengths=[],
        weaknesses=[],
        missing_skills=[],
    ))
    db_session.commit()
    return resume


def test_job_description_upload_returns_skill_match(client, db_session, auth_headers):
    headers = auth_headers()
    user = db_session.query(User).filter(User.email == "user@example.com").one()
    _add_completed_cv(db_session, user.id, ["python", "postgres"])

    response = client.post(
        "/api/cv/match-job-description",
        headers=headers,
        files={
            "file": (
                "backend-role.txt",
                b"Backend role requires Python, PostgreSQL, and AWS.",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "file_name": "backend-role.txt",
        "match_score": 67,
        "required_skills": ["aws", "postgresql", "python"],
        "matched_skills": ["postgresql", "python"],
        "missing_skills": ["aws"],
    }


def test_job_description_match_requires_an_analyzed_cv(client, auth_headers):
    response = client.post(
        "/api/cv/match-job-description",
        headers=auth_headers(),
        files={"file": ("role.txt", b"Python developer", "text/plain")},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CV_ANALYSIS_REQUIRED"


def test_job_description_match_reports_when_no_skills_are_detected(
    client, db_session, auth_headers
):
    headers = auth_headers()
    user = db_session.query(User).filter(User.email == "user@example.com").one()
    _add_completed_cv(db_session, user.id, ["python"])

    response = client.post(
        "/api/cv/match-job-description",
        headers=headers,
        files={"file": ("role.txt", b"A friendly and collaborative workplace.", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "NO_JOB_SKILLS"
