"""Background email jobs for CodeCrews."""

import logging

from flask import has_app_context

logger = logging.getLogger(__name__)


def send_mail_job(subject, recipients, text_body, html_body=None):
    """
    Send an email using the existing CodeCrews mailer.

    Uses the current Flask application context when available.
    Creates an application context when executed by an RQ worker.

    Failed deliveries raise an exception so RQ can retry the job.
    The three-retry policy is configured in app/jobs/queue.py.
    """

    def deliver():
        from app.services.mailer import send_email

        result = send_email(
            subject,
            recipients,
            text_body,
            html_body,
        )

        if not result:
            raise RuntimeError("Email delivery failed.")

        return True

    try:
        if has_app_context():
            return deliver()

        from app import create_app

        app = create_app()

        with app.app_context():
            return deliver()

    except Exception as exc:
        logger.error(
            "Background email job failed. Error type: %s",
            type(exc).__name__,
        )
        raise
