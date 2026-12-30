"""User role model for the P6B identity system."""

import logging
import uuid

from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text

from app.extensions import db

logger = logging.getLogger(__name__)


class UserRole(db.Model):
    __tablename__ = "user_roles"

    __table_args__ = (
        CheckConstraint(
            "role IN ('buyer', 'coder', 'student', 'admin')",
            name="ck_user_roles_role",
        ),
        UniqueConstraint(
            "user_id",
            "role",
            name="uq_user_roles_user_role",
        ),
        Index(
            "uq_user_roles_single_admin",
            "role",
            unique=True,
            postgresql_where=text("role = 'admin'"),
            sqlite_where=text("role = 'admin'"),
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

    role = db.Column(
        db.String(20),
        nullable=False,
    )

    user = db.relationship(
        "User",
        back_populates="roles",
    )

    def __repr__(self):
        return f"<UserRole user_id={self.user_id!r} role={self.role!r}>"
