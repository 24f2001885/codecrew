# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: app/services/auth.py   (owner: harshlata, phase P6B round 1)
#
# register(), verify_email(), authenticate(), issue_token(), consume_token().
# Tokens: 32 random bytes, stored hashed, single use. 18+ declaration required.
# No route is switched over in this round.
#
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
#
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.

"""Authentication services for the P6B identity system."""

import base64
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import func
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models.user import User
from app.models.user_role import UserRole
from app.models.auth_token import AuthToken

logger = logging.getLogger(__name__)

ALLOWED_ROLES = {"buyer", "coder", "student"}
ALLOWED_PURPOSES = {"verify", "reset", "invite"}


class AuthError(Exception):
    """Raised when an authentication operation cannot be completed."""


def _utc_now():
    return datetime.now(timezone.utc)


def _token_hash(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _token_lifetime(purpose):
    config_keys = {
        "verify": "VERIFY_TOKEN_MAX_AGE",
        "reset": "RESET_TOKEN_MAX_AGE",
        "invite": "INVITE_TOKEN_MAX_AGE",
    }

    defaults = {
        "verify": 3600,
        "reset": 3600,
        "invite": 259200,
    }

    return int(
        current_app.config.get(
            config_keys[purpose],
            defaults[purpose],
        )
    )


def register(
    *,
    email,
    username,
    display_name,
    password,
    age_confirmed,
    roles=None,
):
    """Register an eligible adult user with an unverified account."""

    if age_confirmed is not True:
        raise AuthError("An 18+ eligibility declaration is required.")

    email = (email or "").strip().lower()
    username = (username or "").strip()
    display_name = (display_name or "").strip()

    if not email or not username or not display_name:
        raise AuthError("Email, username and display name are required.")

    if not isinstance(password, str) or not password:
        raise AuthError("A valid password is required.")

    assigned_roles = set(roles or ["student"])

    if not assigned_roles or not assigned_roles.issubset(ALLOWED_ROLES):
        raise AuthError("One or more requested roles are not allowed.")

    existing_user = User.query.filter(
        (func.lower(User.email) == email)
        | (func.lower(User.username) == username.lower())
    ).first()

    if existing_user:
        logger.warning("Registration rejected: duplicate account details.")
        raise AuthError("Email or username is already registered.")

    user = User(
        email=email,
        username=username,
        display_name=display_name,
        status="unverified",
        age_confirmed_at=_utc_now(),
    )
    user.set_password(password)

    try:
        db.session.add(user)
        db.session.flush()

        for role_name in sorted(assigned_roles):
            db.session.add(
                UserRole(
                    user_id=user.id,
                    role=role_name,
                )
            )

        db.session.flush()
        logger.info("User registration created: user_id=%s", user.id)
        return user

    except Exception:
        db.session.rollback()
        logger.exception("User registration failed.")
        raise


def issue_token(user, purpose, expires_in=None):
    """Create a 32-byte random token and store only its SHA-256 hash."""

    if purpose not in ALLOWED_PURPOSES:
        raise AuthError("Invalid token purpose.")

    if user is None or not user.id:
        raise AuthError("A saved user is required.")

    lifetime = (
        int(expires_in)
        if expires_in is not None
        else _token_lifetime(purpose)
    )

    if lifetime <= 0:
        raise AuthError("Token lifetime must be positive.")

    raw_bytes = secrets.token_bytes(32)
    raw_token = base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("=")

    token_record = AuthToken(
        user_id=user.id,
        purpose=purpose,
        token_hash=_token_hash(raw_token),
        expires_at=_utc_now() + timedelta(seconds=lifetime),
    )

    try:
        db.session.add(token_record)
        db.session.flush()
        logger.info(
            "Authentication token issued: user_id=%s purpose=%s",
            user.id,
            purpose,
        )
        return raw_token

    except Exception:
        db.session.rollback()
        logger.exception("Authentication token creation failed.")
        raise


def consume_token(raw_token, purpose):
    """Validate a token and mark it as used exactly once."""

    if not raw_token or purpose not in ALLOWED_PURPOSES:
        raise AuthError("Invalid token or purpose.")

    token_record = AuthToken.query.filter_by(
        token_hash=_token_hash(raw_token),
        purpose=purpose,
    ).first()

    if token_record is None:
        logger.warning("Token rejected: no matching token record.")
        raise AuthError("Invalid token.")

    if token_record.used_at is not None:
        logger.warning(
            "Token rejected: already used. token_id=%s",
            token_record.id,
        )
        raise AuthError("Token has already been used.")

    expiry = token_record.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if expiry <= _utc_now():
        logger.warning(
            "Token rejected: expired. token_id=%s",
            token_record.id,
        )
        raise AuthError("Token has expired.")

    token_record.used_at = _utc_now()

    try:
        db.session.flush()
        return token_record
    except Exception:
        db.session.rollback()
        logger.exception("Token consumption failed.")
        raise


def verify_email(raw_token):
    """Verify an email address using a valid single-use token."""

    token_record = consume_token(raw_token, "verify")
    user = db.session.get(User, token_record.user_id)

    if user is None:
        raise AuthError("The associated user does not exist.")

    if user.status != "unverified":
        raise AuthError("This account cannot be verified in its current state.")

    user.email_verified_at = _utc_now()
    user.status = "active"

    try:
        db.session.flush()
        logger.info("Email verified: user_id=%s", user.id)
        return user
    except Exception:
        db.session.rollback()
        logger.exception("Email verification failed.")
        raise


def authenticate(identifier, password):
    """Authenticate an active user by email or username."""

    if not identifier or not isinstance(password, str):
        logger.warning("Authentication rejected: missing credentials.")
        return None

    normalized_identifier = identifier.strip().lower()

    user = User.query.filter(
        (func.lower(User.email) == normalized_identifier)
        | (func.lower(User.username) == normalized_identifier)
    ).first()

    if user is None or not user.check_password(password):
        logger.warning("Authentication failed: invalid credentials.")
        return None

    if user.status != "active" or user.email_verified_at is None:
        logger.warning(
            "Authentication rejected: account not active or verified. "
            "user_id=%s",
            user.id,
        )
        return None

    user.last_login_at = _utc_now()
    db.session.flush()

    logger.info("User authenticated: user_id=%s", user.id)
    return user
