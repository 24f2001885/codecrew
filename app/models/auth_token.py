
"""Secure, single-use authentication token model."""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint

from app.extensions import db

logger = logging.getLogger(__name__)


class AuthToken(db.Model):
    __tablename__ = "auth_tokens"

    __table_args__ = (
        CheckConstraint(
            "purpose IN ('verify', 'reset', 'invite')",
            name="ck_auth_tokens_purpose",
        ),
    )

    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    user_id = db.Column(
        db.String(36),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    purpose = db.Column(
        db.String(20),
        nullable=False,
    )

    token_hash = db.Column(
        db.String(64),
        nullable=False,
        unique=True,
        index=True,
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
    )

    used_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship(
        "User",
        back_populates="auth_tokens",
    )

    @property
    def is_used(self):
        return self.used_at is not None

    def is_expired(self):
        now = datetime.now(timezone.utc)
        expiry = self.expires_at

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

        return expiry <= now

    def __repr__(self):
        return (
            f"<AuthToken user_id={self.user_id!r} "
            f"purpose={self.purpose!r} used={self.is_used}>"
        )
