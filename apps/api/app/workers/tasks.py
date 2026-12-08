from datetime import UTC, timedelta

from sqlalchemy import select

from app.core.database import create_sync_session_factory
from app.models.base import utc_now
from app.models.operations import FollowUp, Notification
from app.services.realtime_service import publish_event_sync
from app.workers.celery_app import celery_app

_SyncSessionLocal = create_sync_session_factory()


@celery_app.task(name="app.workers.tasks.scan_followup_reminders")
def scan_followup_reminders() -> dict[str, int]:
    """Periodic Celery Beat task checking Pending/Due follow-ups in UTC."""
    now = utc_now()
    due_marked = 0
    overdue_marked = 0
    emitted: list[tuple[str, str, str | None, str, str, str, str]] = []

    with _SyncSessionLocal() as db:
        rows = (
            db.execute(
                select(FollowUp).where(
                    FollowUp.status.in_(["Pending", "Due"]),
                    FollowUp.due_at <= now,
                )
            )
            .scalars()
            .all()
        )
        for fu in rows:
            due_utc = fu.due_at
            if due_utc.tzinfo is None:

                due_utc = due_utc.replace(tzinfo=UTC)

            if (now - due_utc) >= timedelta(minutes=15):
                if fu.status != "Overdue":
                    fu.status = "Overdue"
                    overdue_marked += 1
            elif fu.status == "Pending":
                fu.status = "Due"
                due_marked += 1

            if fu.reminder_sent_at is None:
                fu.reminder_sent_at = now
                notif = Notification(
                    organization_id=fu.organization_id,
                    branch_id=fu.branch_id,
                    user_id=fu.assigned_to_user_id,
                    event_type="followup.due",
                    title="Follow-up Reminder Due",
                    body=f"{fu.title} is due now.",
                    entity_type="follow_up",
                    entity_id=fu.id,
                )
                db.add(notif)
                db.flush()
                emitted.append((
                    fu.organization_id,
                    fu.branch_id,
                    fu.team_id,
                    fu.assigned_to_user_id,
                    fu.id,
                    fu.title,
                    notif.id,
                ))
        db.commit()

    for org_id, branch_id, team_id, uid, fu_id, title, notif_id in emitted:
        publish_event_sync(
            organization_id=org_id,
            branch_id=branch_id,
            team_id=team_id,
            user_id=uid,
            event_type="followup.due",
            payload={"followup_id": fu_id, "title": title, "notification_id": notif_id},
        )
        publish_event_sync(
            organization_id=org_id,
            branch_id=branch_id,
            team_id=team_id,
            user_id=uid,
            event_type="notification.created",
            payload={"notification_id": notif_id, "title": "Follow-up Reminder Due", "body": f"{title} is due now."},
        )

    return {
        "due_marked": due_marked,
        "overdue_marked": overdue_marked,
        "reminders_sent": len(emitted),
    }
