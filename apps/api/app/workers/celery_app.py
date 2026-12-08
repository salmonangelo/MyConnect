from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "myconnect",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    beat_schedule={
        "scan-followup-reminders-every-30s": {
            "task": "app.workers.tasks.scan_followup_reminders",
            "schedule": 30.0,
        },
    },
)
