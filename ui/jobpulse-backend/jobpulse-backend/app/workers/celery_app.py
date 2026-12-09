from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "jobpulse",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "mark-stale-jobs-daily": {
            "task": "app.workers.tasks.mark_stale_jobs_task",
            "schedule": 24 * 60 * 60,  # daily; override via CELERY_BEAT_SCHEDULE env if needed
        },
        "mark-expired-jobs-daily": {
            "task": "app.workers.tasks.mark_expired_jobs_task",
            "schedule": 24 * 60 * 60,
        },
    },
)
