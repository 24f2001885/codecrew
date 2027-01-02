"""TDR notification creation and preference handling."""

import logging

from app.extensions import db
from app.models.notification import Notification, NotificationPreference

logger = logging.getLogger(__name__)

SKILL_ALERT_TYPE = "skill_alert"


def notify(user, type, title, link):
    """
    Create a notification for a user.

    Skill-alert notifications are created only when the user
    explicitly enables project_skill_alerts.

    Returns:
        Notification: The created notification.
        None: When alerts are disabled or creation fails.

    The caller controls the outer database transaction.
    """

    user_id = getattr(user, "id", None)
    notification_type = str(type or "").strip()
    notification_title = str(title or "").strip()

    if not user_id or not notification_type or not notification_title:
        logger.warning(
            "Notification skipped because required input is missing "
            "(has_user=%s, has_type=%s, has_title=%s).",
            bool(user_id),
            bool(notification_type),
            bool(notification_title),
        )
        return None

    try:
        # Skill alerts require explicit user consent.
        if notification_type.lower() == SKILL_ALERT_TYPE:
            preference = db.session.get(
                NotificationPreference,
                user_id,
            )

            # Missing preference records also mean alerts are disabled.
            if preference is None or not preference.project_skill_alerts:
                return None

        notification = Notification(
            user_id=user_id,
            type=notification_type,
            title=notification_title,
            link=link,
        )

        # A savepoint keeps notification insertion failures isolated
        # from the caller's existing transaction.
        with db.session.begin_nested():
            db.session.add(notification)
            db.session.flush()

        return notification

    except Exception as exc:
        logger.error(
            "Notification creation failed "
            "(user_id=%s, notification_type=%s, error_type=%s).",
            user_id,
            notification_type,
            type(exc).__name__,
        )
        return None
