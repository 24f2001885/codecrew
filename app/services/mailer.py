"""Queued email operations for CodeCrews."""

import logging
from functools import wraps

from flask import current_app, render_template, url_for
from flask_mail import Message

from app.extensions import mail

logger = logging.getLogger(__name__)


def _mail_failure_safe(function):
    """
    Prevent email preparation or queue failures from propagating
    into application database transactions.
    """

    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception as exc:
            logger.error(
                "Mail operation failed (operation=%s, error_type=%s).",
                function.__name__,
                type(exc).__name__,
            )
            return False

    return wrapper


def _send(subject, body, recipients, extra_headers=None, html=None):
    """
    Low-level synchronous email delivery.

    Used by send_email(), which is called by the background mail job.
    This function never queues another job.
    """

    try:
        sender = current_app.config.get(
            "MAIL_DEFAULT_SENDER",
            "noreply@codecrews.example",
        )

        msg = Message(
            subject=subject,
            sender=sender,
            recipients=recipients,
            body=body,
            html=html,
            extra_headers=extra_headers,
        )

        mail.send(msg)
        logger.info("Email delivered successfully.")
        return True

    except Exception as exc:
        logger.error(
            "Email delivery failed (error_type=%s).",
            type(exc).__name__,
        )
        return False


def send_email(
    subject,
    recipients,
    text_body,
    html_body=None,
    extra_headers=None,
):
    """
    Low-level delivery interface for app/jobs/mail.py.

    Backward-compatible with the original four-argument signature.

    IMPORTANT:
    Do not enqueue from this function. Doing so would cause
    recursive background email jobs.
    """

    return _send(
        subject,
        text_body,
        recipients,
        extra_headers=extra_headers,
        html=html_body,
    )


def _queue_email(
    subject,
    recipients,
    text_body,
    html_body=None,
    extra_headers=None,
    operation="email",
):
    """
    Queue an email through the Round 1 RQ infrastructure.

    During testing, enqueue() executes the job synchronously.
    Queue or synchronous delivery failures are handled locally.
    """

    try:
        from app.jobs.mail import send_mail_job
        from app.jobs.queue import enqueue

        enqueue(
            send_mail_job,
            subject,
            recipients,
            text_body,
            html_body,
            extra_headers,
        )

        return True

    except Exception as exc:
        logger.error(
            "Email queue operation failed "
            "(operation=%s, error_type=%s).",
            operation,
            type(exc).__name__,
        )
        return False


@_mail_failure_safe
def send_password_reset_email(admin_user, reset_url):
    """Queue admin password reset instructions."""

    recipient = current_app.config.get(
        "ADMIN_NOTIFICATION_EMAIL",
        "admin@codecrews.example",
    )

    subject = "CodeCrews Admin Password Reset"

    text_body = f"""Hello {admin_user.username},

You requested a password reset for your CodeCrews super-admin account.
Please visit the following link to choose a new password:

{reset_url}

This link is valid for {current_app.config.get('RESET_TOKEN_MAX_AGE', 3600) // 60} minutes and can only be used once.

If you did not request this, you can safely ignore this email.
"""

    return _queue_email(
        subject,
        [recipient],
        text_body,
        operation="send_password_reset_email",
    )


@_mail_failure_safe
def send_contact_notification(contact_message):
    """Queue notification of a new group contact inquiry."""

    recipient = current_app.config.get(
        "ADMIN_NOTIFICATION_EMAIL",
        "admin@codecrews.example",
    )

    group_name = (
        contact_message.group.name
        if contact_message.group
        else "CodeCrews"
    )

    subject = f"New Contact Message — {group_name}"

    try:
        inbox_url = url_for("admin.messages", _external=True)
    except Exception:
        inbox_url = "/admin/messages"

    body = render_template(
        "emails/new_contact.txt",
        group_name=group_name,
        sender_name=contact_message.name,
        sender_email=contact_message.email,
        subject=contact_message.subject,
        message=contact_message.message,
        inbox_url=inbox_url,
    )

    return _queue_email(
        subject,
        [recipient],
        body,
        operation="send_contact_notification",
    )


@_mail_failure_safe
def send_project_request_notification(project_request):
    """Queue notification of a new project request."""

    recipient = current_app.config.get(
        "ADMIN_NOTIFICATION_EMAIL",
        "admin@codecrews.example",
    )

    type_labels = {
        "web_app": "Web App",
        "mobile_app": "Mobile App",
        "desktop_software": "Desktop Software",
        "api_backend": "API / Backend",
        "other": "Other",
    }

    type_label = type_labels.get(
        project_request.project_type,
        project_request.project_type,
    )

    subject = f"New Project Request — {type_label}"

    desc = project_request.description or ""
    excerpt = desc[:300] + ("..." if len(desc) > 300 else "")

    try:
        inbox_url = url_for(
            "admin.project_requests",
            _external=True,
        )
    except Exception:
        inbox_url = "/admin/project-requests"

    body = render_template(
        "emails/new_project_request.txt",
        requester_name=project_request.name,
        requester_email=project_request.email,
        company=project_request.company,
        project_type=type_label,
        budget=project_request.budget_range,
        timeline=project_request.timeline,
        has_attachment=bool(project_request.attachment_path),
        excerpt=excerpt,
        inbox_url=inbox_url,
    )

    return _queue_email(
        subject,
        [recipient],
        body,
        operation="send_project_request_notification",
    )


@_mail_failure_safe
def send_coder_invite(coder, token):
    """Queue an invitation email for a newly created coder."""

    try:
        invite_url = url_for(
            "coder_auth.accept_invite",
            token=token,
            _external=True,
        )
    except Exception:
        invite_url = f"/coder/accept-invite/{token}"

    subject = "Welcome to CodeCrews — Set Up Your Coder Account"

    body = render_template(
        "emails/coder_invite.txt",
        coder=coder,
        invite_url=invite_url,
    )

    try:
        html = render_template(
            "emails/coder_invite.html",
            coder=coder,
            invite_url=invite_url,
        )
    except Exception:
        html = None

    return _queue_email(
        subject,
        [coder.email],
        body,
        html_body=html,
        operation="send_coder_invite",
    )


@_mail_failure_safe
def send_coder_password_reset(coder, token):
    """Queue password reset instructions for a coder."""

    try:
        reset_url = url_for(
            "coder_auth.reset_password",
            token=token,
            _external=True,
        )
    except Exception:
        reset_url = f"/coder/reset-password/{token}"

    max_age_min = (
        current_app.config.get("RESET_TOKEN_MAX_AGE", 3600) // 60
    )

    subject = "CodeCrews Coder Password Reset"

    body = render_template(
        "emails/password_reset_coder.txt",
        coder=coder,
        reset_url=reset_url,
        max_age_minutes=max_age_min,
    )

    try:
        html = render_template(
            "emails/password_reset_coder.html",
            coder=coder,
            reset_url=reset_url,
            max_age_minutes=max_age_min,
        )
    except Exception:
        html = None

    return _queue_email(
        subject,
        [coder.email],
        body,
        html_body=html,
        operation="send_coder_password_reset",
    )


@_mail_failure_safe
def send_opportunity_assigned(coder, grant):
    """
    Queue a project opportunity notification.

    Confidential requester details are not included.
    """

    try:
        opp_url = url_for(
            "coder.opportunity_detail",
            request_id=grant.request_id,
            _external=True,
        )
    except Exception:
        opp_url = f"/coder/opportunities/{grant.request_id}"

    scope_label = (
        "Brief Only"
        if grant.scope == "brief_only"
        else "Brief & Contact Details"
    )

    subject = "New Project Opportunity Assigned — CodeCrews"

    body = render_template(
        "emails/opportunity_assigned.txt",
        coder=coder,
        scope=scope_label,
        opportunity_url=opp_url,
    )

    try:
        html = render_template(
            "emails/opportunity_assigned.html",
            coder=coder,
            scope=scope_label,
            opportunity_url=opp_url,
        )
    except Exception:
        html = None

    return _queue_email(
        subject,
        [coder.email],
        body,
        html_body=html,
        operation="send_opportunity_assigned",
    )


@_mail_failure_safe
def send_application_verify(application, verify_url):
    """Queue application email verification instructions."""

    subject = "Verify Your Email — CodeCrews Coder Pool"

    max_age_days = (
        current_app.config.get("APPLICATION_VERIFY_MAX_AGE", 604800)
        // 86400
    )

    body = render_template(
        "emails/application_verify.txt",
        application=application,
        verify_url=verify_url,
        max_age_days=max_age_days,
    )

    try:
        html = render_template(
            "emails/application_verify.html",
            application=application,
            verify_url=verify_url,
            max_age_days=max_age_days,
        )
    except Exception:
        html = None

    return _queue_email(
        subject,
        [application.email],
        body,
        html_body=html,
        operation="send_application_verify",
    )


@_mail_failure_safe
def send_application_new_admin(application):
    """Queue notification of a newly verified coder application."""

    recipient = current_app.config.get(
        "ADMIN_NOTIFICATION_EMAIL",
        "admin@codecrews.example",
    )

    subject = (
        f"New Verified Coder Application — {application.name}"
    )

    try:
        inbox_url = url_for(
            "admin.coder_application_detail",
            id=application.id,
            _external=True,
        )
    except Exception:
        inbox_url = (
            f"/admin/coder-applications/{application.id}"
        )

    body = render_template(
        "emails/application_new_admin.txt",
        application=application,
        inbox_url=inbox_url,
    )

    return _queue_email(
        subject,
        [recipient],
        body,
        operation="send_application_new_admin",
    )


@_mail_failure_safe
def send_domain_alert(
    recipient_email,
    summary,
    interested_url,
    unsubscribe_url,
):
    """
    Queue anonymized domain alert email.

    Preserves List-Unsubscribe headers.
    Requester identifying information is excluded.
    """

    subject = "New Project in Your Domain — CodeCrews Alert"

    body = render_template(
        "emails/domain_alert.txt",
        summary=summary,
        interested_url=interested_url,
        unsubscribe_url=unsubscribe_url,
    )

    try:
        html = render_template(
            "emails/domain_alert.html",
            summary=summary,
            interested_url=interested_url,
            unsubscribe_url=unsubscribe_url,
        )
    except Exception:
        html = None

    extra_headers = {
        "List-Unsubscribe": f"<{unsubscribe_url}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }

    return _queue_email(
        subject,
        [recipient_email],
        body,
        html_body=html,
        extra_headers=extra_headers,
        operation="send_domain_alert",
    )
