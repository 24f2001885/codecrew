"""Background email jobs for CodeCrews."""

import logging

from flask import has_app_context

logger = logging.getLogger(__name__)


def send_mail_job(
    subject,
    recipients,
    text_body,
    html_body=None,
    extra_headers=None,
):
    """
    Perform actual email delivery.

    Supports optional headers and RQ retries.
    Never queues itself.
    """

    def deliver():
        from app.services.mailer import send_email

        if extra_headers is None:
            result = send_email(
                subject, recipients, text_body, html_body
            )
        else:
            result = send_email(
                subject, recipients, text_body, html_body, extra_headers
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
            "Background email job failed (error_type=%s).",
            type(exc).__name__,
        )
        raise
