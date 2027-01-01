"""Tests for Harshlata's P6B Round 2 implementation."""

import logging
from datetime import datetime, timedelta, timezone

import click
import pytest

from app.extensions import db
from app.models.admin_user import AdminUser
from app.models.coder_user import CoderUser
from app.models.project_request import ProjectRequest
from app.models.request_access_grant import RequestAccessGrant
from app.models.user import User
from app.models.user_role import UserRole
from app.security.totp import (
    consume_recovery_code,
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    generate_totp_secret,
    totp_code,
    verify_totp,
)
from app.services.access import granted_request_for_coder
from app.services.auth import issue_token
from app.services.migrate_admin import move_admin_to_users

logger = logging.getLogger(__name__)


@pytest.fixture(autouse=True)
def _use_app_context(app):
    yield


def _create_user(email, username, role, password="TestPassword123!", status="active"):
    user = User(
        email=email,
        username=username,
        display_name=username,
        status=status,
        email_verified_at=datetime.now(timezone.utc) if status == "active" else None,
        age_confirmed_at=datetime.now(timezone.utc),
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    db.session.add(UserRole(user_id=user.id, role=role))
    db.session.commit()
    return user


def test_move_admin_is_idempotent_and_requires_email(monkeypatch):
    admin = AdminUser(username="legacyadmin")
    admin.set_password("AdminPass123!")
    db.session.add(admin)
    db.session.commit()

    monkeypatch.delenv("ADMIN_SEED_EMAIL", raising=False)
    with pytest.raises(click.ClickException):
        move_admin_to_users()

    user1, created1 = move_admin_to_users(email="admin@example.com")
    assert created1 is True
    assert user1.id == admin.id
    assert user1.password_hash == admin.password_hash
    assert any(r.role == "admin" for r in user1.roles)

    # Running a second time is idempotent
    user2, created2 = move_admin_to_users(email="admin@example.com")
    assert created2 is False
    assert user2.id == admin.id

    # Legacy admin_users row is kept for rollback
    assert db.session.get(AdminUser, admin.id) is not None


def test_old_admin_cookie_is_anonymous(client):
    admin = AdminUser(username="oldcookieadmin")
    admin.set_password("AdminPass123!")
    db.session.add(admin)
    db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = f"admin:{admin.id}"
        sess["_fresh"] = True

    resp = client.get("/buyer/dashboard")
    assert resp.status_code in (302, 401, 403)


def test_totp_encryption_verification_and_recovery_codes():
    secret = generate_totp_secret()
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret

    code = totp_code(secret)
    assert verify_totp(secret, code) is True
    assert verify_totp(secret, "000000" if code != "000000" else "111111") is False

    plain_codes, hashed_codes = generate_recovery_codes(count=4)
    assert len(plain_codes) == 4
    ok, remaining = consume_recovery_code(hashed_codes, plain_codes[0])
    assert ok is True
    assert len(remaining) == 3

    # Single-use: consuming same code again fails
    ok_again, _ = consume_recovery_code(remaining, plain_codes[0])
    assert ok_again is False


def test_registration_verification_login_and_admin_blocked(client):
    # Admin cannot self-register
    bad = client.post(
        "/register",
        json={
            "email": "hack@example.com",
            "username": "hackadmin",
            "display_name": "Hack",
            "password": "Password123!",
            "age_confirmed": True,
            "role": "admin",
        },
        headers={"Accept": "application/json"},
    )
    assert bad.status_code == 403

    # Valid buyer registration
    res = client.post(
        "/register",
        json={
            "email": "buyer1@example.com",
            "username": "buyer1",
            "display_name": "Buyer One",
            "password": "Password123!",
            "age_confirmed": True,
            "role": "buyer",
        },
        headers={"Accept": "application/json"},
    )
    assert res.status_code == 201
    user = User.query.filter_by(email="buyer1@example.com").first()
    assert user is not None
    assert user.status == "unverified"

    # Verify email
    token = issue_token(user, "verify")
    db.session.commit()
    v_res = client.get(f"/verify/{token}", headers={"Accept": "application/json"})
    assert v_res.status_code == 200
    assert db.session.get(User, user.id).status == "active"

    # Generic reply on forgot-password
    fp_missing = client.post(
        "/forgot-password",
        json={"email": "nobody@example.com"},
        headers={"Accept": "application/json"},
    )
    fp_real = client.post(
        "/forgot-password",
        json={"email": "buyer1@example.com"},
        headers={"Accept": "application/json"},
    )
    assert fp_missing.status_code == 200
    assert fp_real.status_code == 200
    assert fp_missing.get_json() == fp_real.get_json()


def test_role_isolation_between_buyer_and_student(client):
    buyer = _create_user("b_iso@example.com", "b_iso", "buyer")
    with client.session_transaction() as sess:
        sess["_user_id"] = buyer.get_id()
        sess["_fresh"] = True

    assert client.get("/buyer/dashboard").status_code == 200
    assert client.get("/student/dashboard").status_code == 403


def test_revoked_and_expired_grants_return_404_and_hide_internal_notes():
    from app.models.group import Group
    from app.models.member import Member

    group = Group(name="Grant Squad", slug="grant-squad")
    db.session.add(group)
    db.session.flush()

    member = Member(group_id=group.id, name="Grant Coder")
    db.session.add(member)
    db.session.flush()

    coder = CoderUser(member_id=member.id, username="grantcoder", email="gc@example.com", status="active")
    coder.set_password("CoderPass123!")
    db.session.add(coder)

    req = ProjectRequest(
        name="Secret Client",
        email="client@example.com",
        project_type="Web App",
        budget_range="$5k",
        timeline="1 month",
        description="Build a dashboard",
    )
    db.session.add(req)
    db.session.flush()

    # Active brief_only grant
    active_grant = RequestAccessGrant(
        project_request_id=req.id,
        coder_id=coder.id,
        scope="brief_only",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.session.add(active_grant)
    db.session.commit()

    data = granted_request_for_coder(coder, req.id)
    assert data["id"] == req.id
    assert "internal_notes" not in data
    assert data["email"] is None

    # Revoked grant -> 404
    active_grant.revoked_at = datetime.now(timezone.utc)
    db.session.commit()
    with pytest.raises(Exception) as exc_info:
        granted_request_for_coder(coder, req.id)
    assert getattr(exc_info.value, "code", None) == 404

    # Expired grant -> 404
    active_grant.revoked_at = None
    active_grant.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.session.commit()
    with pytest.raises(Exception) as exc_info:
        granted_request_for_coder(coder, req.id)
    assert getattr(exc_info.value, "code", None) == 404
