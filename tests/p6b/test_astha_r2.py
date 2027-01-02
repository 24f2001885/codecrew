"""Round 2 tests for file backfill, download access, queued mail and notifications."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import app.jobs.queue as queue_service
import app.services.files as file_service
import app.services.mailer as mailer_service
import app.services.notify as notify_service
from app.extensions import db
from app.models.file import File
from app.models.notification import Notification, NotificationPreference
from app.models.project_request import ProjectRequest
from app.models.user import User
from app.jobs.mail import send_mail_job


def create_user(suffix):
    user = User(
        email=f"r2-{suffix}@example.com",
        username=f"r2-{suffix}",
        display_name="Round 2 Test User",
        status="active",
    )
    db.session.add(user)
    db.session.flush()
    return user


def create_file(owner_id, storage_key, stored_path, scan_status="clean"):
    content = stored_path.read_bytes()

    record = File(
        owner_id=owner_id,
        storage_key=storage_key,
        original_name="attachment.pdf",
        mime_type="application/pdf",
        size_bytes=len(content),
        purpose="project_request",
        scan_status=scan_status,
        checksum=hashlib.sha256(content).hexdigest(),
    )
    db.session.add(record)
    db.session.flush()
    return record


# ---------------------------------------------------------
# Legacy attachment backfill
# ---------------------------------------------------------


def test_backfill_files_is_idempotent(app, tmp_path, monkeypatch):
    legacy_path = tmp_path / "legacy-attachment.pdf"
    content = b"%PDF-1.4 round two test attachment"
    legacy_path.write_bytes(content)

    storage_key = "files/legacy-attachment.pdf"

    monkeypatch.setattr(
        file_service,
        "_legacy_attachment_path",
        lambda attachment_path: (storage_key, legacy_path),
    )

    def mark_clean(file_record, path):
        file_record.scan_status = "clean"

    monkeypatch.setattr(file_service, "_scan_file", mark_clean)

    with app.app_context():
        project_request = ProjectRequest(
            name="Backfill Test",
            email="backfill@example.com",
            project_type="web_app",
            description="Backfill idempotency test",
            attachment_path="legacy/attachment.pdf",
        )
        db.session.add(project_request)
        db.session.flush()
        request_id = project_request.id

        first_run = file_service.backfill_files()

        db.session.refresh(project_request)
        linked_file_id = project_request.attachment_file_id

        assert first_run["converted"] == 1
        assert linked_file_id is not None

        file_record = db.session.get(File, linked_file_id)
        assert file_record is not None
        assert file_record.checksum == hashlib.sha256(content).hexdigest()
        assert file_record.scan_status == "clean"

        second_run = file_service.backfill_files()

        db.session.refresh(project_request)

        assert second_run["converted"] == 0
        assert second_run["already_linked"] == 1
        assert project_request.attachment_file_id == linked_file_id
        assert ProjectRequest.query.filter_by(id=request_id).count() == 1
        assert File.query.filter_by(storage_key=storage_key).count() == 1


# ---------------------------------------------------------
# File download permissions
# ---------------------------------------------------------


def test_file_download_is_allowed_for_owner_only(
    app, tmp_path, monkeypatch
):
    stored_path = tmp_path / "owner-file.pdf"
    stored_path.write_bytes(b"%PDF-1.4 private owner file")

    monkeypatch.setattr(
        file_service,
        "_storage_path",
        lambda storage_key: stored_path,
    )

    with app.app_context():
        owner = create_user("owner")
        stranger = create_user("stranger")

        record = create_file(
            owner.id,
            "files/owner-file.pdf",
            stored_path,
        )

        assert file_service.can_download(record, user=owner) is True
        assert file_service.can_download(record, user=stranger) is False
        assert file_service.can_download(record) is False


def test_infected_file_cannot_be_downloaded_even_by_admin(
    app, tmp_path, monkeypatch
):
    stored_path = tmp_path / "infected-file.pdf"
    stored_path.write_bytes(b"%PDF-1.4 infected test file")

    monkeypatch.setattr(
        file_service,
        "_storage_path",
        lambda storage_key: stored_path,
    )

    with app.app_context():
        record = create_file(
            None,
            "files/infected-file.pdf",
            stored_path,
            scan_status="infected",
        )

        assert file_service.can_download(record, is_admin=True) is False
        assert file_service.can_download(record) is False


# ---------------------------------------------------------
# Queued mail
# ---------------------------------------------------------


def test_password_reset_mail_is_queued(app, monkeypatch):
    captured = {}

    def fake_enqueue(job, *args):
        captured["job"] = job
        captured["args"] = args
        return "fake-queued-job"

    monkeypatch.setattr(queue_service, "enqueue", fake_enqueue)

    with app.app_context():
        admin = SimpleNamespace(username="round2-admin")

        result = mailer_service.send_password_reset_email(
            admin,
            "https://example.test/reset/test-token",
        )

        assert result is True

    assert captured["job"] is send_mail_job

    subject, recipients, text_body, html_body, extra_headers = (
        captured["args"]
    )

    assert "Password Reset" in subject
    assert recipients == [
        app.config.get(
            "ADMIN_NOTIFICATION_EMAIL",
            "admin@codecrews.example",
        )
    ]
    assert "https://example.test/reset/test-token" in text_body
    assert html_body is None
    assert extra_headers is None


# ---------------------------------------------------------
# Skill-alert notification preferences
# ---------------------------------------------------------


def test_skill_alerts_are_disabled_without_preference(app):
    with app.app_context():
        user = create_user("no-preference")

        assert db.session.get(NotificationPreference, user.id) is None

        result = notify_service.notify(
            user,
            "skill_alert",
            "New matching project",
            "/projects",
        )

        assert result is None
        assert Notification.query.filter_by(user_id=user.id).count() == 0


def test_skill_alerts_require_explicit_opt_in(app):
    with app.app_context():
        user = create_user("opt-in")

        preference = NotificationPreference(user_id=user.id)
        db.session.add(preference)
        db.session.flush()

        assert preference.project_skill_alerts is False

        disabled_result = notify_service.notify(
            user,
            "skill_alert",
            "New matching project",
            "/projects",
        )

        assert disabled_result is None
        assert Notification.query.filter_by(user_id=user.id).count() == 0

        preference.project_skill_alerts = True
        db.session.flush()

        enabled_result = notify_service.notify(
            user,
            "skill_alert",
            "New matching project",
            "/projects",
        )

        assert enabled_result is not None
        assert enabled_result.user_id == user.id
        assert enabled_result.type == "skill_alert"
        assert enabled_result.title == "New matching project"
        assert enabled_result.link == "/projects"
        assert Notification.query.filter_by(user_id=user.id).count() == 1
