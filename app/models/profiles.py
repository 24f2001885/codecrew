# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: app/models/profiles.py   (owner: harshlata, phase P6B round 1)
#
# buyer_profiles, coder_profiles, student_profiles, each one-to-one with users (TDR 4.1).
#
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
#
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.

"""One-to-one profile models for buyer, coder and student users."""

import logging
import uuid

from app.extensions import db

logger = logging.getLogger(__name__)


class BuyerProfile(db.Model):
    __tablename__ = "buyer_profiles"

    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    user_id = db.Column(
        db.String(36),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    user = db.relationship(
        "User",
        back_populates="buyer_profile",
    )

    def __repr__(self):
        return f"<BuyerProfile user_id={self.user_id!r}>"


class CoderProfile(db.Model):
    __tablename__ = "coder_profiles"

    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    user_id = db.Column(
        db.String(36),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    user = db.relationship(
        "User",
        back_populates="coder_profile",
    )

    def __repr__(self):
        return f"<CoderProfile user_id={self.user_id!r}>"


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    user_id = db.Column(
        db.String(36),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    user = db.relationship(
        "User",
        back_populates="student_profile",
    )

    def __repr__(self):
        return f"<StudentProfile user_id={self.user_id!r}>"
