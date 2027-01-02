

"""Private file metadata model."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index

from app.extensions import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class File(db.Model):
    __tablename__ = "files"

    __table_args__ = (
        CheckConstraint(
            "scan_status IN ('pending', 'clean', 'infected')",
            name="ck_files_scan_status",
        ),
        CheckConstraint(
            "size_bytes >= 0",
            name="ck_files_size_nonnegative",
        ),
        Index("ix_files_owner_id", "owner_id"),
        Index("ix_files_scan_status", "scan_status"),
    )

    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    owner_id = db.Column(
        db.String(36),
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    storage_key = db.Column(
        db.String(512),
        nullable=False,
        unique=True,
    )

    original_name = db.Column(
        db.String(255),
        nullable=False,
    )

    mime_type = db.Column(
        db.String(150),
        nullable=False,
    )

    size_bytes = db.Column(
        db.BigInteger,
        nullable=False,
    )

    purpose = db.Column(
        db.String(80),
        nullable=False,
    )

    scan_status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
    )

    checksum = db.Column(
        db.String(64),
        nullable=True,
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=_utcnow,
    )

    owner = db.relationship(
        "User",
        backref=db.backref("uploaded_files", lazy="dynamic"),
    )

    def __repr__(self):
        return (
            f"<File id={self.id!r} "
            f"name={self.original_name!r} "
            f"status={self.scan_status!r}>"
        )
