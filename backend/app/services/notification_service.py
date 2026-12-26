import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.db.mongodb import database
from app.repositories.notification_repository import (
    create_notification,
    enqueue_email_delivery,
    get_due_email_deliveries,
    get_or_create_preferences,
    set_notification_email_status,
    update_email_delivery,
)
from app.repositories.user_repository import get_user_by_id
from app.schemas.application import ApplicationStatus
from app.schemas.eligibility import EligibilityStatus
from app.schemas.notification import EmailDeliveryStatus, NotificationCategory
from app.services.email_service import (
    dispatch_email,
    is_valid_email,
    render_notification_email,
)
from app.services.eligibility_service import evaluate_eligibility

logger = logging.getLogger("eduscholar.notifications")

users_collection = database["users"]
students_collection = database["students"]
scholarships_collection = database["scholarships"]
saved_scholarships_collection = database["saved_scholarships"]
applications_collection = database["applications"]

REMINDER_DAYS = (7, 3, 1)


def _should_send_email(user: dict, prefs: dict, category: str) -> tuple[bool, str | None]:
    if not user.get("is_active", False):
        return False, "User account is inactive"
    if not is_valid_email(user.get("email")):
        return False, "Invalid recipient email address"
    if not prefs.get("email_enabled", True):
        return False, "Email notifications disabled globally"
    categories = prefs.get("categories") or {}
    if not categories.get(category, True):
        return False, f"Email notifications disabled for {category}"
    return True, None


def _deliver_single_email(delivery: dict) -> str:
    """Attempt delivery for one email_deliveries document. Returns final status."""
    delivery_id = str(delivery["_id"])
    attempts = int(delivery.get("attempts", 0)) + 1
    max_attempts = int(delivery.get("max_attempts", max(1, settings.EMAIL_MAX_RETRIES)))
    now = datetime.now(timezone.utc)

    try:
        dispatch_email(
            to_email=delivery["recipient_email"],
            subject=delivery["subject"],
            text_body=delivery["text_body"],
            html_body=delivery["html_body"],
        )
        update_email_delivery(
            delivery_id,
            {
                "status": EmailDeliveryStatus.SENT.value,
                "attempts": attempts,
                "sent_at": now,
                "next_retry_at": None,
                "last_error": None,
            },
        )
        set_notification_email_status(
            delivery["notification_id"], EmailDeliveryStatus.SENT.value
        )
        return EmailDeliveryStatus.SENT.value
    except Exception as exc:
        error_msg = f"{type(exc).__name__}: {str(exc)[:300]}"
        logger.warning(
            "Email delivery failed (attempt %d/%d) for delivery=%s: %s",
            attempts,
            max_attempts,
            delivery_id,
            error_msg,
        )
        if attempts >= max_attempts:
            new_status = EmailDeliveryStatus.FAILED.value
            next_retry = None
        else:
            new_status = EmailDeliveryStatus.RETRYING.value
            backoff_minutes = min(60, 2 ** attempts)
            next_retry = now + timedelta(minutes=backoff_minutes)

        update_email_delivery(
            delivery_id,
            {
                "status": new_status,
                "attempts": attempts,
                "last_error": error_msg,
                "next_retry_at": next_retry,
            },
        )
        set_notification_email_status(delivery["notification_id"], new_status)
        return new_status


def process_pending_emails(limit: int = 25) -> dict[str, int]:
    """Process due pending/retrying email deliveries."""
    counts = {"processed": 0, "sent": 0, "retrying": 0, "failed": 0}
    due = get_due_email_deliveries(limit=limit)
    for delivery in due:
        counts["processed"] += 1
        final_status = _deliver_single_email(delivery)
        if final_status == EmailDeliveryStatus.SENT.value:
            counts["sent"] += 1
        elif final_status == EmailDeliveryStatus.RETRYING.value:
            counts["retrying"] += 1
        else:
            counts["failed"] += 1
    return counts


def send_notification(
    *,
    user_id: str,
    category: NotificationCategory | str,
    title: str,
    message: str,
    idempotency_key: str,
    link: str | None = None,
    scholarship_id: str | None = None,
    application_id: str | None = None,
    deadline_label: str | None = None,
    deliver_email_now: bool = False,
) -> dict | None:
    """
    Create an in-app notification (if enabled) and enqueue an email delivery
    according to the user's preferences. Safe & idempotent.
    """
    cat_value = category.value if isinstance(category, NotificationCategory) else str(category)
    user = get_user_by_id(user_id)
    if not user:
        return None

    prefs = get_or_create_preferences(user_id)
    email_allowed, skip_reason = _should_send_email(user, prefs, cat_value)
    in_app_allowed = bool(prefs.get("in_app_enabled", True))

    if not in_app_allowed and not email_allowed:
        return None

    initial_email_status = (
        EmailDeliveryStatus.PENDING.value
        if email_allowed
        else EmailDeliveryStatus.SKIPPED.value
    )

    notification = create_notification(
        user_id=user_id,
        category=cat_value,
        title=title,
        message=message,
        idempotency_key=idempotency_key,
        link=link,
        scholarship_id=scholarship_id,
        application_id=application_id,
        email_status=initial_email_status,
    )
    if notification is None:
        # Duplicate event for this user
        return None

    notification_id = str(notification["_id"])

    if email_allowed:
        subject, text_body, html_body = render_notification_email(
            title=title,
            message=message,
            recipient_name=user.get("full_name"),
            link_path=link or "/student/notifications",
            deadline_label=deadline_label,
        )
        delivery = enqueue_email_delivery(
            notification_id=notification_id,
            user_id=user_id,
            recipient_email=user["email"],
            category=cat_value,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            idempotency_key=f"email:{idempotency_key}",
            status=EmailDeliveryStatus.PENDING.value,
        )
        if deliver_email_now and delivery is not None:
            _deliver_single_email(delivery)
    elif skip_reason:
        # Record skipped only if recipient email is syntactically valid or account active for auditability
        if is_valid_email(user.get("email")):
            subject, text_body, html_body = render_notification_email(
                title=title,
                message=message,
                recipient_name=user.get("full_name"),
                link_path=link or "/student/notifications",
                deadline_label=deadline_label,
            )
            enqueue_email_delivery(
                notification_id=notification_id,
                user_id=user_id,
                recipient_email=user["email"],
                category=cat_value,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                idempotency_key=f"email:{idempotency_key}",
                status=EmailDeliveryStatus.SKIPPED.value,
                last_error=skip_reason,
            )

    return notification


def notify_account_event(
    *,
    user_id: str,
    title: str,
    message: str,
    event_key: str,
    link: str = "/student/profile",
) -> dict | None:
    return send_notification(
        user_id=user_id,
        category=NotificationCategory.ACCOUNT_UPDATE,
        title=title,
        message=message,
        idempotency_key=f"account:{user_id}:{event_key}",
        link=link,
    )


def notify_application_status_change(
    *,
    application: dict,
    new_status: str,
    admin_remarks: str | None = None,
) -> dict | None:
    student_id = application.get("student_id")
    scholarship_id = application.get("scholarship_id")
    application_id = str(application["_id"])

    from bson import ObjectId

    student = (
        students_collection.find_one({"_id": ObjectId(student_id)})
        if student_id and ObjectId.is_valid(student_id)
        else None
    )
    if not student:
        return None
    user_id = student.get("user_id")
    if not user_id:
        return None

    scholarship = (
        scholarships_collection.find_one({"_id": ObjectId(scholarship_id)})
        if scholarship_id and ObjectId.is_valid(scholarship_id)
        else None
    )
    sch_title = scholarship.get("title") if scholarship else "your scholarship"
    status_label = new_status.replace("_", " ").title()

    message = f"Your application for '{sch_title}' is now {status_label}."
    if admin_remarks:
        message += f" Remarks: {admin_remarks}"

    updated_ts = application.get("updated_at")
    version_key = (
        updated_ts.isoformat() if isinstance(updated_ts, datetime) else new_status
    )

    return send_notification(
        user_id=user_id,
        category=NotificationCategory.APPLICATION_STATUS,
        title=f"Application {status_label}: {sch_title}",
        message=message,
        idempotency_key=f"app_status:{application_id}:{new_status}:{version_key}",
        link="/student/applications",
        scholarship_id=scholarship_id,
        application_id=application_id,
    )


def notify_students_for_published_scholarship(scholarship: dict) -> dict[str, int]:
    """
    Notify active students when a scholarship is published (non-archived).
    - Students who MATCH eligibility receive NEW_MATCHING_SCHOLARSHIP.
    - Students whose profile is INCOMPLETE receive NEW_SCHOLARSHIP_ANNOUNCEMENT.
    - Students who FAIL mandatory eligibility (UNMATCHED) are NOT notified.
    """
    counts = {"matched": 0, "announcements": 0, "skipped_ineligible": 0}
    if not scholarship.get("is_published") or scholarship.get("is_archived"):
        return counts

    scholarship_id = str(scholarship["_id"])
    title = scholarship.get("title", "New Scholarship")
    provider = scholarship.get("provider", "Scholarship Provider")
    deadline = scholarship.get("application_deadline")
    deadline_label = (
        deadline.strftime("%d %b %Y") if isinstance(deadline, datetime) else None
    )

    for student in students_collection.find({}):
        user_id = student.get("user_id")
        if not user_id:
            continue
        user = get_user_by_id(user_id)
        if not user or not user.get("is_active", False) or user.get("role") != "STUDENT":
            continue

        evaluation = evaluate_eligibility(student, scholarship)
        status_val = evaluation["status"]

        if status_val == EligibilityStatus.MATCHED.value:
            res = send_notification(
                user_id=user_id,
                category=NotificationCategory.NEW_MATCHING_SCHOLARSHIP,
                title=f"New Matching Scholarship: {title}",
                message=f"'{title}' by {provider} matches your current student profile.",
                idempotency_key=f"match:{scholarship_id}:{user_id}",
                link=f"/scholarships/{scholarship_id}",
                scholarship_id=scholarship_id,
                deadline_label=deadline_label,
            )
            if res is not None:
                counts["matched"] += 1
        elif status_val == EligibilityStatus.INCOMPLETE.value:
            missing = ", ".join(evaluation.get("missing_fields", []))
            res = send_notification(
                user_id=user_id,
                category=NotificationCategory.NEW_SCHOLARSHIP_ANNOUNCEMENT,
                title=f"New Scholarship Announced: {title}",
                message=(
                    f"'{title}' by {provider} is now published. "
                    f"Complete your profile ({missing}) to confirm eligibility."
                ),
                idempotency_key=f"announce:{scholarship_id}:{user_id}",
                link=f"/scholarships/{scholarship_id}",
                scholarship_id=scholarship_id,
                deadline_label=deadline_label,
            )
            if res is not None:
                counts["announcements"] += 1
        else:
            counts["skipped_ineligible"] += 1

    return counts


def send_deadline_reminders(reference_now: datetime | None = None) -> dict[str, int]:
    """
    Send 7-day, 3-day, and 1-day deadline reminders in Asia/Kolkata timezone.
    Targets students who saved the scholarship or have an active (non-withdrawn)
    application for it. Never sends duplicates or reminders for expired/withdrawn items.
    """
    tz = ZoneInfo(settings.TIMEZONE)
    now_local = (reference_now or datetime.now(timezone.utc)).astimezone(tz)
    today_local = now_local.date()

    counts = {"checked": 0, "sent": 0}
    target_deadlines = {days: today_local + timedelta(days=days) for days in REMINDER_DAYS}

    scholarships = list(
        scholarships_collection.find(
            {"is_published": True, "is_archived": {"$ne": True}}
        )
    )

    for scholarship in scholarships:
        deadline = scholarship.get("application_deadline")
        if not isinstance(deadline, datetime):
            continue
        deadline_date = deadline.date()
        days_left = None
        for d, target in target_deadlines.items():
            if deadline_date == target:
                days_left = d
                break
        if days_left is None:
            continue

        counts["checked"] += 1
        scholarship_id = str(scholarship["_id"])
        sch_title = scholarship.get("title", "Scholarship")
        deadline_label = deadline_date.strftime("%d %b %Y")

        # Gather student_ids from saved scholarships and non-withdrawn applications
        recipient_student_ids: set[str] = set()
        for saved in saved_scholarships_collection.find(
            {"scholarship_id": scholarship_id}, {"student_id": 1}
        ):
            recipient_student_ids.add(saved["student_id"])

        withdrawn_student_ids: set[str] = set()
        for app in applications_collection.find(
            {"scholarship_id": scholarship_id}, {"student_id": 1, "status": 1}
        ):
            if app.get("status") == ApplicationStatus.WITHDRAWN.value:
                withdrawn_student_ids.add(app["student_id"])
            else:
                recipient_student_ids.add(app["student_id"])

        recipient_student_ids -= withdrawn_student_ids

        from bson import ObjectId

        for student_id in recipient_student_ids:
            if not ObjectId.is_valid(student_id):
                continue
            student = students_collection.find_one({"_id": ObjectId(student_id)})
            if not student or not student.get("user_id"):
                continue

            day_word = "day" if days_left == 1 else "days"
            res = send_notification(
                user_id=student["user_id"],
                category=NotificationCategory.SCHOLARSHIP_DEADLINE,
                title=f"Deadline Reminder ({days_left} {day_word} left): {sch_title}",
                message=(
                    f"The application deadline for '{sch_title}' is in {days_left} {day_word} "
                    f"({deadline_label}). Submit before it closes."
                ),
                idempotency_key=f"deadline:{scholarship_id}:{student['user_id']}:{days_left}d:{deadline_date.isoformat()}",
                link=f"/scholarships/{scholarship_id}",
                scholarship_id=scholarship_id,
                deadline_label=deadline_label,
            )
            if res is not None:
                counts["sent"] += 1

    return counts
