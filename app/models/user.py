# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: app/models/user.py   (owner: harshlata, phase P6B round 1)
#
# Table users: id String(36), email unique on lower(), username unique, display_name,
# password_hash nullable, status (invited|unverified|active|suspended|closed),
# email_verified_at, age_confirmed_at, session_version default 1,
# totp_secret_encrypted, last_login_at, created_at, updated_at.
#
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
#
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.

"""Core user account model for the P6B identity system."""

import logging
import uuid
from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Index, func
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db

logger = logging.getLogger(__name__)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "status IN ('invited', 'unverified', 'active', 'suspended', 'closed')",
            name="ck_users_status",
        ),
    )

    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    email = db.Column(db.String(255), nullable=False)

    username = db.Column(
        db.String(80),
        nullable=False,
        unique=True,
        index=True,
    )

    display_name = db.Column(db.String(120), nullable=False)

    password_hash = db.Column(db.String(255), nullable=True)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="unverified",
        index=True,
    )

    email_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)

    age_confirmed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    session_version = db.Column(
        db.Integer,
        nullable=False,
        default=1,
    )

    totp_secret_encrypted = db.Column(db.String(512), nullable=True)

    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    roles = db.relationship(
        "UserRole",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    auth_tokens = db.relationship(
        "AuthToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    buyer_profile = db.relationship(
        "BuyerProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    coder_profile = db.relationship(
        "CoderProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    student_profile = db.relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def set_password(self, password):
        if not isinstance(password, str) or not password:
            raise ValueError("A non-empty password is required.")

        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return bool(
            self.password_hash
            and isinstance(password, str)
            and check_password_hash(self.password_hash, password)
        )

    def get_id(self):
        return f"user:{self.id}"

    def __repr__(self):
        return f"<User username={self.username!r} status={self.status!r}>"


# Enforce case-insensitive email uniqueness.
Index(
    "uq_users_email_lower",
    func.lower(User.email),
    unique=True,
)
