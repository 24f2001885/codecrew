"""Role-based access control decorators for P6B Round 2."""

import logging
from functools import wraps

from flask import abort, redirect, request, url_for
from flask_login import current_user

logger = logging.getLogger(__name__)


def _user_role_names(user) -> set[str]:
    """Return the set of role names assigned to a User (or legacy role attr)."""
    roles = set()
    rel = getattr(user, "roles", None)
    if rel is not None:
        try:
            for r in rel:
                name = getattr(r, "role", None)
                if name:
                    roles.add(name)
        except TypeError:
            pass
    legacy_role = getattr(user, "role", None)
    if legacy_role:
        roles.add("admin" if legacy_role == "super_admin" else legacy_role)
    return roles


def roles_required(*required_roles):
    """Ensure current_user is authenticated, active, and has one of required_roles."""
    allowed = set(required_roles)

    def decorator(view):
        @wraps(view)
        def decorated_view(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("accounts.login", next=request.path))
            status = getattr(current_user, "status", None)
            if status is not None and status != "active":
                logger.warning(
                    "Denied access to inactive user_id=%s status=%s",
                    getattr(current_user, "id", None),
                    status,
                )
                abort(403)
            user_roles = _user_role_names(current_user)
            if not user_roles.intersection(allowed):
                logger.warning(
                    "Denied access to user_id=%s roles=%s required=%s path=%s",
                    getattr(current_user, "id", None),
                    sorted(user_roles),
                    sorted(allowed),
                    request.path,
                )
                abort(403)
            return view(*args, **kwargs)

        return decorated_view

    return decorator


def super_admin_required(view):
    """Alias for admin role guard so existing admin routes continue to work."""
    @wraps(view)
    def decorated_view(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login", next=request.path))
        user_roles = _user_role_names(current_user)
        if "admin" not in user_roles:
            logger.warning(
                "Denied admin access to user_id=%s path=%s",
                getattr(current_user, "id", None),
                request.path,
            )
            abort(403)
        return view(*args, **kwargs)

    return decorated_view


def coder_required(view):
    """Ensure current_user is authenticated, active, and has role 'coder'.

    Redirects unauthenticated users to coder_auth.login (falling back to accounts.login).
    """
    @wraps(view)
    def decorated_view(*args, **kwargs):
        if not current_user.is_authenticated:
            from werkzeug.routing import BuildError

            try:
                return redirect(url_for("coder_auth.login", next=request.path))
            except BuildError:
                return redirect(url_for("accounts.login", next=request.path))
        status = getattr(current_user, "status", None)
        if status is not None and status != "active":
            logger.warning(
                "Denied coder access to inactive user_id=%s status=%s",
                getattr(current_user, "id", None),
                status,
            )
            abort(403)
        user_roles = _user_role_names(current_user)
        if "coder" not in user_roles:
            logger.warning(
                "Denied coder access to user_id=%s roles=%s path=%s",
                getattr(current_user, "id", None),
                sorted(user_roles),
                request.path,
            )
            abort(403)
        return view(*args, **kwargs)

    return decorated_view


def apply_guard_to_blueprint(blueprint, guard, allow_endpoints=()):
    """Register a blueprint.before_request hook enforcing `guard`."""
    @blueprint.before_request
    def blueprint_guard():
        endpoint = request.endpoint
        short_endpoint = endpoint.split(".", 1)[-1] if endpoint and "." in endpoint else endpoint
        if endpoint in allow_endpoints or short_endpoint in allow_endpoints:
            return None

        @guard
        def _guarded():
            return None

        return _guarded()
