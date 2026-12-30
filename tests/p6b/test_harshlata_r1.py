# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: tests/p6b/test_harshlata_r1.py   (owner: harshlata, phase P6B round 1)
#
# Test models, constraints (second admin fails, duplicate email fails), token single
# use and expiry, and register/authenticate. Use fixtures from tests/conftest.py.
#
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
#
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.

"""Tests for Harshlata's P6B Round 1 implementation."""

import logging
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError
from app.models.audit_log import AuditLog
from app.extensions import db
from app.models.user import User
from app.models.user_role import UserRole
from app.models.profiles import BuyerProfile, CoderProfile, StudentProfile
from app.models.auth_token import AuthToken
from app.services.auth import (
    AuthError,
    authenticate,
    consume_token,
    issue_token,
    register,
    verify_email,
)
@pytest.fixture(autouse=True)
def _use_app_context(app):
    """Use the existing app fixture and its database context."""
    yield

logger = logging.getLogger(__name__)


def create_user(
    email="test@example.com",
    username="testuser",
    status="unverified",
):
    user = User(
        email=email,
        username=username,
        display_name="Test User",
        status=status,
    )
    user.set_password("TestPassword123!")
    db.session.add(user)
    db.session.flush()
    return user


def test_user_model_and_password_hash():
    user = create_user()

    assert user.id is not None
    assert user.email == "test@example.com"
    assert user.password_hash != "TestPassword123!"
    assert user.check_password("TestPassword123!")
    assert not user.check_password("WrongPassword")


def test_duplicate_email_is_rejected():
    create_user(email="duplicate@example.com")
    db.session.commit()

    duplicate = User(
        email="duplicate@example.com",
        username="anotheruser",
        display_name="Another User",
    )
    db.session.add(duplicate)

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_duplicate_email_with_different_case_is_rejected():
    create_user(email="CaseTest@example.com")
    db.session.commit()

    duplicate = User(
        email="casetest@example.com",
        username="caseuser",
        display_name="Case User",
    )
    db.session.add(duplicate)

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_allowed_user_roles():
    user = create_user()

    role = UserRole(user_id=user.id, role="buyer")
    db.session.add(role)
    db.session.commit()

    assert role.role == "buyer"


def test_invalid_role_is_rejected():
    user = create_user()

    db.session.add(
        UserRole(
            user_id=user.id,
            role="unknown",
        )
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_duplicate_user_role_is_rejected():
    user = create_user()

    db.session.add_all(
        [
            UserRole(user_id=user.id, role="student"),
            UserRole(user_id=user.id, role="student"),
        ]
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_second_admin_role_is_rejected():
    first_user = create_user(
        email="admin1@example.com",
        username="admin1",
    )
    second_user = create_user(
        email="admin2@example.com",
        username="admin2",
    )

    db.session.add(
        UserRole(user_id=first_user.id, role="admin")
    )
    db.session.commit()

    db.session.add(
        UserRole(user_id=second_user.id, role="admin")
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_profile_relationships_are_one_to_one():
    user = create_user()

    user.buyer_profile = BuyerProfile()
    user.coder_profile = CoderProfile()
    user.student_profile = StudentProfile()

    db.session.commit()

    assert user.buyer_profile.user_id == user.id
    assert user.coder_profile.user_id == user.id
    assert user.student_profile.user_id == user.id


def test_token_is_stored_as_hash_and_can_be_consumed_once():
    user = create_user()
    db.session.commit()

    raw_token = issue_token(user, "verify")
    db.session.commit()

    token_record = AuthToken.query.filter_by(
        user_id=user.id,
        purpose="verify",
    ).first()

    assert token_record is not None
    assert token_record.token_hash != raw_token

    consumed = consume_token(raw_token, "verify")
    assert consumed.used_at is not None

    db.session.commit()

    with pytest.raises(AuthError):
        consume_token(raw_token, "verify")


def test_expired_token_is_rejected():
    user = create_user()
    db.session.commit()

    raw_token = issue_token(user, "reset")
    db.session.commit()

    token_record = AuthToken.query.filter_by(
        user_id=user.id,
        purpose="reset",
    ).first()

    token_record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()

    with pytest.raises(AuthError):
        consume_token(raw_token, "reset")


def test_registration_requires_age_confirmation():
    with pytest.raises(AuthError):
        register(
            email="new@example.com",
            username="newuser",
            display_name="New User",
            password="TestPassword123!",
            age_confirmed=False,
        )

    assert User.query.filter_by(email="new@example.com").first() is None


def test_registration_and_authentication():
    user = register(
        email="new@example.com",
        username="newuser",
        display_name="New User",
        password="TestPassword123!",
        age_confirmed=True,
        roles=["student"],
    )
    db.session.commit()

    assert user.status == "unverified"
    assert authenticate("new@example.com", "TestPassword123!") is None

    raw_token = issue_token(user, "verify")
    db.session.commit()

    verified_user = verify_email(raw_token)
    db.session.commit()

    assert verified_user.status == "active"
    assert verified_user.email_verified_at is not None

    authenticated_user = authenticate(
        "newuser",
        "TestPassword123!",
    )

    assert authenticated_user is not None
    assert authenticated_user.id == user.id


def test_registration_rejects_duplicate_email():
    create_user(email="existing@example.com")
    db.session.commit()

    with pytest.raises(AuthError):
        register(
            email="existing@example.com",
            username="differentuser",
            display_name="Different User",
            password="TestPassword123!",
            age_confirmed=True,
        )


def test_token_purpose_is_validated():
    user = create_user()
    db.session.commit()

    with pytest.raises(AuthError):
        issue_token(user, "invalid-purpose")

def test_audit_log_can_be_created():
    """Verify that audit log records can be created and retrieved."""
    audit = AuditLog(
        actor_type="system",
        actor_id="test-actor",
        action="user.created",
        target_type="user",
        target_id="test-user",
        summary="Test user created",
        details={"source": "test"},
        ip_address="127.0.0.1",
    )

    db.session.add(audit)
    db.session.commit()

    saved = AuditLog.query.filter_by(action="user.created").first()

    assert saved is not None
    assert saved.actor_id == "test-actor"
    assert saved.target_type == "user"
    assert saved.target_id == "test-user"
    assert saved.details == {"source": "test"}
    assert saved.ip_address == "127.0.0.1"


def test_audit_log_cannot_be_updated():
    """Verify that existing audit log records cannot be updated."""
    audit = AuditLog(
        actor_type="system",
        action="user.created",
        summary="Original summary",
    )

    db.session.add(audit)
    db.session.commit()

    audit.summary = "Changed summary"

    with pytest.raises(ValueError, match="append-only"):
        db.session.commit()

    db.session.rollback()


def test_audit_log_cannot_be_deleted():
    """Verify that existing audit log records cannot be deleted."""
    audit = AuditLog(
        actor_type="system",
        action="user.created",
        summary="Test record",
    )

    db.session.add(audit)
    db.session.commit()

    audit_id = audit.id
    db.session.delete(audit)

    with pytest.raises(ValueError, match="append-only"):
        db.session.commit()

    db.session.rollback()

    saved = db.session.get(AuditLog, audit_id)
    assert saved is not None