"""User account routes for P6B Round 2."""

import logging

from flask import Blueprint, flash, jsonify, redirect, request, url_for
from flask_login import current_user, login_user, logout_user

from app.extensions import db, limiter
from app.models.user import User
from app.services.auth import (
    AuthError,
    authenticate,
    consume_token,
    issue_token,
    register,
    verify_email,
)

logger = logging.getLogger(__name__)

accounts_bp = Blueprint("accounts", __name__)

ALLOWED_SIGNUP_ROLES = {"buyer", "coder", "student"}


def _is_json_request() -> bool:
    return request.is_json or "application/json" in request.headers.get("Accept", "")


def _reply(message: str, status: int = 200, redirect_endpoint: str | None = None):
    if _is_json_request():
        return jsonify({"message": message}), status
    flash(message, "success" if status < 400 else "danger")
    if redirect_endpoint:
        return redirect(url_for(redirect_endpoint))
    return message, status


@accounts_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def register_account():
    if request.method == "GET":
        return jsonify({"message": "Submit email, username, display_name, password, age_confirmed, and role."}), 200

    data = request.get_json(silent=True) if request.is_json else request.form
    email = (data.get("email") or "").strip().lower()
    username = (data.get("username") or "").strip()
    display_name = (data.get("display_name") or username).strip()
    password = data.get("password") or ""
    age_raw = data.get("age_confirmed", False)
    age_confirmed = age_raw is True or str(age_raw).lower() in {"true", "1", "yes", "on"}

    role = (data.get("role") or "student").strip().lower()
    if role == "admin" or role not in ALLOWED_SIGNUP_ROLES:
        logger.warning("Blocked registration attempt with disallowed role: %s", role)
        return _reply("That role cannot be self-registered.", 403)

    try:
        user = register(
            email=email,
            username=username,
            display_name=display_name,
            password=password,
            age_confirmed=age_confirmed,
            roles=[role],
        )
        raw_token = issue_token(user, "verify")
        db.session.commit()
        logger.info("Account registered: user_id=%s role=%s", user.id, role)
        if _is_json_request():
            return jsonify({"message": "Account created. Please verify your email.", "user_id": user.id}), 201
        return _reply("Account created. Please verify your email.", 201, "accounts.login")
    except AuthError as exc:
        db.session.rollback()
        logger.warning("Registration failed: %s", exc)
        return _reply(str(exc), 400)


@accounts_bp.route("/verify/<token>", methods=["GET"])
def verify_account(token):
    try:
        user = verify_email(token)
        db.session.commit()
        logger.info("Account email verified: user_id=%s", user.id)
        return _reply("Your email has been verified. You can now sign in.", 200, "accounts.login")
    except AuthError as exc:
        db.session.rollback()
        logger.warning("Email verification failed: %s", exc)
        return _reply(str(exc), 400)


@accounts_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if request.method == "GET":
        if current_user.is_authenticated:
            return jsonify({"message": "Already signed in."}), 200
        return jsonify({"message": "Submit identifier (email or username) and password."}), 200

    data = request.get_json(silent=True) if request.is_json else request.form
    identifier = (data.get("identifier") or data.get("email") or data.get("username") or "").strip()
    password = data.get("password") or ""

    user = authenticate(identifier, password)
    if user is None:
        return _reply("Invalid credentials or account not active.", 401)

    logout_user()
    login_user(user)
    db.session.commit()
    logger.info("User signed in: user_id=%s", user.id)
    if _is_json_request():
        return jsonify({"message": "Signed in.", "user_id": user.id}), 200
    next_page = request.args.get("next")
    if next_page and next_page.startswith("/"):
        return redirect(next_page)
    return redirect(url_for("public.index"))


@accounts_bp.route("/logout", methods=["GET", "POST"])
def logout():
    logout_user()
    return _reply("You have been logged out.", 200, "accounts.login")


@accounts_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    if request.method == "GET":
        return jsonify({"message": "Submit your email to request a password reset."}), 200

    data = request.get_json(silent=True) if request.is_json else request.form
    email = (data.get("email") or "").strip().lower()
    if email:
        user = User.query.filter(db.func.lower(User.email) == email).first()
        if user:
            try:
                issue_token(user, "reset")
                db.session.commit()
                logger.info("Password reset token issued for user_id=%s", user.id)
            except AuthError as exc:
                db.session.rollback()
                logger.warning("Failed to issue reset token: %s", exc)

    # Always return a generic reply to prevent account enumeration
    return _reply("If that account exists, a password reset link has been sent.", 200)


@accounts_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if request.method == "GET":
        return jsonify({"message": "Submit a new password."}), 200

    data = request.get_json(silent=True) if request.is_json else request.form
    new_password = data.get("password") or ""
    if not new_password:
        return _reply("A new password is required.", 400)

    try:
        token_record = consume_token(token, "reset")
        user = db.session.get(User, token_record.user_id)
        if user is None:
            db.session.rollback()
            return _reply("The associated account does not exist.", 400)
        user.set_password(new_password)
        user.session_version = (user.session_version or 1) + 1
        db.session.commit()
        logger.info("Password reset completed: user_id=%s", user.id)
        return _reply("Password has been reset. Please sign in.", 200, "accounts.login")
    except AuthError as exc:
        db.session.rollback()
        logger.warning("Password reset failed: %s", exc)
        return _reply(str(exc), 400)


@accounts_bp.route("/accept-invite/<token>", methods=["GET", "POST"])
def accept_invite(token):
    if request.method == "GET":
        return jsonify({"message": "Submit password and age_confirmed=true to accept invite."}), 200

    data = request.get_json(silent=True) if request.is_json else request.form
    new_password = data.get("password") or ""
    age_raw = data.get("age_confirmed", False)
    age_confirmed = age_raw is True or str(age_raw).lower() in {"true", "1", "yes", "on"}
    if not age_confirmed:
        return _reply("An 18+ eligibility declaration is required.", 400)
    if not new_password:
        return _reply("A password is required.", 400)

    try:
        token_record = consume_token(token, "invite")
        user = db.session.get(User, token_record.user_id)
        if user is None:
            db.session.rollback()
            return _reply("The associated account does not exist.", 400)
        user.set_password(new_password)
        user.status = "active"
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        user.email_verified_at = now
        user.age_confirmed_at = now
        db.session.commit()
        logger.info("Invite accepted: user_id=%s", user.id)
        return _reply("Invite accepted. Your account is now active.", 200, "accounts.login")
    except AuthError as exc:
        db.session.rollback()
        logger.warning("Invite acceptance failed: %s", exc)
        return _reply(str(exc), 400)
