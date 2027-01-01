"""Admin authentication routes for P6B Round 2."""

import logging

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func

from app.extensions import db, limiter
from app.forms.auth_forms import ForgotPasswordForm, LoginForm, ResetPasswordForm
from app.models.user import User
from app.models.user_role import UserRole
from app.security.totp import decrypt_secret, verify_totp
from app.services.auth import AuthError, consume_token, issue_token
from app.services.mailer import send_password_reset_email

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, url_prefix="/admin")


def _find_admin_user(identifier: str) -> User | None:
    """Find an active User who holds the 'admin' role.

    If no User exists yet but a legacy AdminUser row matches, mirror it into
    users with the same id and password_hash so session cookies use the new
    `user:<id>:<session_version>` format while keeping admin_users intact.
    """
    if not identifier:
        return None
    norm = identifier.strip().lower()
    user = (
        User.query.join(UserRole, User.id == UserRole.user_id)
        .filter(
            UserRole.role == "admin",
            (func.lower(User.username) == norm) | (func.lower(User.email) == norm),
        )
        .first()
    )
    if user is not None:
        return user

    from app.models.admin_user import AdminUser

    legacy = AdminUser.query.filter(func.lower(AdminUser.username) == norm).first()
    if legacy is None:
        return None

    existing = db.session.get(User, legacy.id)
    if existing is not None:
        if not any(r.role == "admin" for r in existing.roles):
            db.session.add(UserRole(user_id=existing.id, role="admin"))
            db.session.commit()
        return existing

    mirrored = User(
        id=legacy.id,
        email=f"{legacy.username.lower()}@admin.local",
        username=legacy.username,
        display_name="Super Admin",
        password_hash=legacy.password_hash,
        status="active",
        session_version=1,
    )
    db.session.add(mirrored)
    db.session.flush()
    db.session.add(UserRole(user_id=mirrored.id, role="admin"))
    db.session.commit()
    logger.info("Mirrored legacy AdminUser id=%s into users on login.", legacy.id)
    return mirrored


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        has_admin = any(getattr(r, "role", None) == "admin" for r in getattr(current_user, "roles", []))
        if has_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("public.index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = _find_admin_user(form.username.data.strip())
        if user and user.status == "active" and user.check_password(form.password.data):
            if user.totp_secret_encrypted:
                totp_input = (request.form.get("totp_code") or "").strip()
                if not totp_input:
                    session["pending_admin_id"] = user.id
                    flash("Please enter your TOTP code to complete sign-in.", "info")
                    return render_template("admin/login.html", form=form, require_totp=True)
                try:
                    secret = decrypt_secret(user.totp_secret_encrypted)
                except ValueError:
                    logger.error("Failed to decrypt TOTP secret for admin user_id=%s", user.id)
                    flash("Authentication configuration error. Contact support.", "danger")
                    return render_template("admin/login.html", form=form), 500
                if not verify_totp(secret, totp_input):
                    logger.warning("Admin TOTP verification failed for user_id=%s", user.id)
                    flash("Invalid TOTP code.", "danger")
                    return render_template("admin/login.html", form=form, require_totp=True), 401

            session.pop("pending_admin_id", None)
            logout_user()
            login_user(user)
            logger.info("Admin signed in: user_id=%s", user.id)
            flash("Welcome back!", "success")
            next_page = request.args.get("next")
            if next_page and next_page.startswith("/"):
                return redirect(next_page)
            return redirect(url_for("admin.dashboard"))
        logger.warning("Failed admin login attempt.")
        flash("Invalid username or password.", "danger")

    return render_template("admin/login.html", form=form)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    logout_user()
    session.pop("pending_admin_id", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))

    form = ForgotPasswordForm()
    if form.validate_on_submit():
        admin = _find_admin_user(form.username.data.strip())
        if admin:
            try:
                token = issue_token(admin, "reset")
                db.session.commit()
                reset_url = url_for("auth.reset_password", token=token, _external=True)
                send_password_reset_email(admin, reset_url)
                logger.info("Admin password reset token issued for user_id=%s", admin.id)
            except AuthError as exc:
                db.session.rollback()
                logger.warning("Admin reset token issuance failed: %s", exc)

        # Generic flash message regardless of whether user exists
        flash("If that account exists, a reset link has been sent to the administrator email.", "info")
        return redirect(url_for("auth.login"))

    return render_template("admin/forgot_password.html", form=form)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        try:
            token_record = consume_token(token, "reset")
            admin = db.session.get(User, token_record.user_id)
            if not admin:
                db.session.rollback()
                flash("The account associated with this reset link no longer exists.", "danger")
                return redirect(url_for("auth.forgot_password"))
            admin.set_password(form.password.data)
            admin.session_version = (admin.session_version or 1) + 1
            db.session.commit()
            logger.info("Admin password reset completed for user_id=%s", admin.id)
            flash("Your password has been successfully reset. Please log in with your new password.", "success")
            return redirect(url_for("auth.login"))
        except AuthError as exc:
            db.session.rollback()
            # Compatibility fallback for legacy signed admin_reset tokens
            from app.models.admin_user import AdminUser
            from app.services.tokens import fingerprint, max_age_for, read_token

            payload = read_token("admin_reset", token, max_age=max_age_for("admin_reset"))
            if payload and isinstance(payload, dict) and "id" in payload and "fp" in payload:
                legacy_admin = db.session.get(AdminUser, payload["id"])
                if legacy_admin and fingerprint(legacy_admin.password_hash) == payload["fp"]:
                    legacy_admin.set_password(form.password.data)
                    mirrored = db.session.get(User, legacy_admin.id)
                    if mirrored:
                        mirrored.set_password(form.password.data)
                        mirrored.session_version = (mirrored.session_version or 1) + 1
                    db.session.commit()
                    flash("Your password has been successfully reset. Please log in with your new password.", "success")
                    return redirect(url_for("auth.login"))
            logger.warning("Admin password reset failed: %s", exc)
            flash("The password reset link is invalid, already used, or has expired.", "danger")
            return redirect(url_for("auth.forgot_password"))

    return render_template("admin/reset_password.html", form=form, token=token)
