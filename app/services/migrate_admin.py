"""Idempotent CLI command to migrate legacy admin_users into users."""

import logging
import os

import click
from flask.cli import with_appcontext

from app.extensions import db
from app.models.admin_user import AdminUser
from app.models.user import User
from app.models.user_role import UserRole

logger = logging.getLogger(__name__)


def move_admin_to_users(email: str | None = None) -> tuple[User, bool]:
    """Copy the legacy admin_users row into users with role 'admin'.

    Keeps the existing admin_users row intact for rollback.
    Idempotent: calling again returns the existing User and created=False.
    """
    seed_email = (email or os.environ.get("ADMIN_SEED_EMAIL") or "").strip().lower()
    if not seed_email:
        logger.error("move-admin failed: ADMIN_SEED_EMAIL is missing.")
        raise click.ClickException(
            "ADMIN_SEED_EMAIL is required to migrate the admin account into users."
        )

    admin = AdminUser.query.order_by(AdminUser.created_at.asc()).first()
    if admin is None:
        logger.error("move-admin failed: no admin_users row found.")
        raise click.ClickException("No row found in admin_users to migrate.")

    existing = db.session.get(User, admin.id)
    if existing is not None:
        has_admin_role = (
            UserRole.query.filter_by(user_id=existing.id, role="admin").first() is not None
        )
        if not has_admin_role:
            db.session.add(UserRole(user_id=existing.id, role="admin"))
            db.session.commit()
        logger.info("move-admin: admin already present in users (id=%s).", existing.id)
        return existing, False

    user = User(
        id=admin.id,
        email=seed_email,
        username=admin.username,
        display_name=admin.username,
        password_hash=admin.password_hash,
        status="active",
        session_version=1,
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(UserRole(user_id=user.id, role="admin"))
    db.session.commit()
    logger.info("move-admin: migrated admin_users row id=%s into users.", user.id)
    return user, True


@click.command("move-admin")
@click.option(
    "--email",
    default=None,
    help="Admin email address (defaults to ADMIN_SEED_EMAIL env var).",
)
@with_appcontext
def move_admin_command(email):
    """Idempotently copy admin_users row into users with role 'admin'."""
    user, created = move_admin_to_users(email=email)
    if created:
        click.echo(f"Migrated admin '{user.username}' ({user.id}) into users with role 'admin'.")
    else:
        click.echo(f"Admin '{user.username}' ({user.id}) is already present in users.")


def register_move_admin_command(app):
    """Register the `flask move-admin` CLI command on the Flask app."""
    if "move-admin" not in app.cli.commands:
        app.cli.add_command(move_admin_command)
