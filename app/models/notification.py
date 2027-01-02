
"""Notification and notification preference models."""

import uuid

from sqlalchemy import Index

from app.extensions import db


class Notification(db.Model):
    __tablename__ = "notifications"

    __table_args__ = (
        Index(
            "ix_notifications_user_id_read_at",
            "user_id",
            "read_at",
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

    type = db.Column(
        db.String(80),
        nullable=False,
    )

    title = db.Column(
        db.String(255),
        nullable=False,
    )

    link = db.Column(
        db.String(512),
        nullable=True,
    )

    read_at = db.Column(
        db.DateTime,
        nullable=True,
    )

    user = db.relationship(
        "User",
        backref=db.backref(
            "notifications",
            lazy="dynamic",
            cascade="all, delete-orphan",
        ),
    )

    def __repr__(self):
        return (
            f"<Notification id={self.id!r} "
            f"user_id={self.user_id!r} "
            f"type={self.type!r}>"
        )


class NotificationPreference(db.Model):
    __tablename__ = "notification_preferences"

    user_id = db.Column(
        db.String(36),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    project_skill_alerts = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    skill_tags = db.Column(
        db.JSON,
        nullable=False,
        default=list,
    )

    user = db.relationship(
        "User",
        backref=db.backref(
            "notification_preferences",
            uselist=False,
            cascade="all, delete-orphan",
        ),
    )

    def __repr__(self):
        return (
            f"<NotificationPreference "
            f"user_id={self.user_id!r} "
            f"project_skill_alerts={self.project_skill_alerts!r}>"
        )
