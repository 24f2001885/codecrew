"""Secure private file download routes."""

import logging

from flask import Blueprint, abort, send_file
from flask_login import current_user

from app.extensions import db
from app.models.file import File
from app.services.files import _storage_path, can_download

logger = logging.getLogger(__name__)

files_bp = Blueprint("files", __name__)


@files_bp.get("/files/<string:file_id>")
def download_file(file_id):
    """Download a file only when the current user is authorized."""

    # Do not reveal whether a file exists to unauthenticated users.
    if not current_user.is_authenticated:
        abort(404)

    file_record = db.session.get(File, file_id)

    if file_record is None:
        abort(404)

    is_admin = getattr(current_user, "role", None) == "super_admin"

    try:
        allowed = can_download(
            file_record,
            user=current_user,
            is_admin=is_admin,
        )
    except Exception as exc:
        logger.error(
            "File authorization check failed "
            "(file_id=%s, error_type=%s).",
            file_id,
            type(exc).__name__,
        )
        abort(404)

    if not allowed:
        abort(404)

    try:
        path = _storage_path(file_record.storage_key)

        if not path.is_file():
            abort(404)

        response = send_file(
            str(path),
            mimetype=file_record.mime_type or "application/octet-stream",
            as_attachment=True,
            download_name=file_record.original_name or "download",
        )

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "private, no-store"

        return response

    except (OSError, ValueError) as exc:
        logger.error(
            "File download failed "
            "(file_id=%s, error_type=%s).",
            file_id,
            type(exc).__name__,
        )
        abort(404)
