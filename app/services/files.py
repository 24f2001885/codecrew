"""Private file storage, access control and legacy attachment backfill."""

import hashlib
import hmac
import logging
import mimetypes
import os
import re
import uuid
from pathlib import Path, PurePosixPath

import click
from flask import current_app
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models.coder_user import CoderUser
from app.models.file import File
from app.models.project_request import ProjectRequest
from app.models.request_access_grant import RequestAccessGrant
from app.services.private_files import private_root
from app.services.scan import scan
from app.services.uploads import UploadError

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024
DEFAULT_MAX_FILE_BYTES = 5 * 1024 * 1024

PROJECT_REQUEST_PURPOSE = "project_request_attachment"


def _sha256_file(path):
    """Calculate a file's SHA-256 checksum."""

    digest = hashlib.sha256()

    with path.open("rb") as uploaded_file:
        while True:
            chunk = uploaded_file.read(CHUNK_SIZE)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def _storage_path(storage_key):
    """
    Resolve a storage key inside the private upload directory.

    Reject absolute paths and directory traversal.
    """

    if (
        not isinstance(storage_key, str)
        or not storage_key
        or "\\" in storage_key
        or "\x00" in storage_key
    ):
        raise ValueError("Invalid storage key.")

    key = PurePosixPath(storage_key)

    if key.is_absolute() or any(
        part in {"", ".", ".."} for part in key.parts
    ):
        raise ValueError("Invalid storage key.")

    root = private_root().resolve()
    target = (root / Path(*key.parts)).resolve()

    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Storage path escapes private directory.") from exc

    return target


def _scan_file(file_record, path):
    """
    Scan a file and update its status.

    A scanner failure leaves the file pending.
    Pending files are never downloadable.
    """

    try:
        result = scan(path)

        if result not in {"clean", "infected"}:
            raise ValueError("Scanner returned an invalid result.")

        file_record.scan_status = result
        return True

    except Exception as exc:
        file_record.scan_status = "pending"

        logger.error(
            "File scan failed (file_id=%s, purpose=%s, error_type=%s).",
            file_record.id,
            file_record.purpose,
            type(exc).__name__,
        )

        return False


def store(file_storage, purpose, owner_id=None):
    """
    Store an uploaded file privately and create its File record.

    The caller is responsible for committing the database transaction.

    Returns the File model instance.
    """

    if not file_storage or not getattr(file_storage, "filename", None):
        raise UploadError("No file was supplied.")

    if not isinstance(purpose, str) or not purpose.strip():
        raise ValueError("A file purpose is required.")

    purpose = purpose.strip()

    if len(purpose) > 80:
        raise ValueError("File purpose is too long.")

    original_name = file_storage.filename.strip()
    original_name = original_name.replace("\\", "/").rsplit("/", 1)[-1]

    original_name = "".join(
        character
        for character in original_name
        if character >= " " and character != "\x7f"
    )[:255]

    if not original_name:
        raise UploadError("Invalid filename.")

    safe_name = secure_filename(original_name)
    extension = Path(safe_name).suffix.lower()

    if not re.fullmatch(r"\.[a-z0-9]{1,12}", extension):
        extension = ""

    max_bytes = int(
        current_app.config.get(
            "MAX_FILE_BYTES",
            DEFAULT_MAX_FILE_BYTES,
        )
    )

    if max_bytes <= 0:
        raise RuntimeError("MAX_FILE_BYTES must be positive.")

    root = private_root()
    storage_directory = root / "files"
    storage_directory.mkdir(parents=True, exist_ok=True)

    storage_name = f"{uuid.uuid4().hex}{extension}"
    storage_key = f"files/{storage_name}"

    destination = _storage_path(storage_key)
    temporary = destination.with_name(destination.name + ".part")

    digest = hashlib.sha256()
    size_bytes = 0

    stream = file_storage.stream

    try:
        stream.seek(0)

        with temporary.open("xb") as output:
            while True:
                chunk = stream.read(CHUNK_SIZE)

                if not chunk:
                    break

                if not isinstance(chunk, bytes):
                    raise UploadError("Invalid uploaded file data.")

                size_bytes += len(chunk)

                if size_bytes > max_bytes:
                    raise UploadError(
                        f"File exceeds the {max_bytes}-byte limit."
                    )

                digest.update(chunk)
                output.write(chunk)

            output.flush()
            os.fsync(output.fileno())

        os.replace(temporary, destination)

        try:
            os.chmod(destination, 0o600)
        except OSError:
            logger.warning(
                "Could not restrict file permissions (storage_key=%s).",
                storage_key,
            )

        file_record = File(
            owner_id=owner_id,
            storage_key=storage_key,
            original_name=original_name,
            mime_type=(
                getattr(file_storage, "mimetype", None)
                or mimetypes.guess_type(original_name)[0]
                or "application/octet-stream"
            )[:150],
            size_bytes=size_bytes,
            purpose=purpose,
            scan_status="pending",
            checksum=digest.hexdigest(),
        )

        db.session.add(file_record)
        db.session.flush()

        _scan_file(file_record, destination)

        try:
            stream.seek(0)
        except (OSError, AttributeError):
            pass

        return file_record

    except Exception as exc:
        temporary.unlink(missing_ok=True)

        # Remove the stored file if database insertion or storage fails.
        if destination.exists():
            destination.unlink(missing_ok=True)

        logger.error(
            "File storage failed (purpose=%s, error_type=%s).",
            purpose,
            type(exc).__name__,
        )

        raise


def _get_project_request(file_record):
    """Find the project request associated with a file."""

    if not hasattr(ProjectRequest, "attachment_file_id"):
        return None

    return ProjectRequest.query.filter_by(
        attachment_file_id=file_record.id
    ).first()


def can_download(
    file_record,
    user=None,
    project_request=None,
    is_admin=False,
):
    """
    Determine whether a user can download a file.

    Requirements:
    - File must exist.
    - Scan status must be clean.
    - Stored checksum must match the actual file.
    - Owner must match, or an active coder grant must exist.
    - Admin permission must be explicitly established by the route.

    is_admin must only be True after the caller has authenticated
    and authorized the administrator.
    """

    if not file_record:
        return False

    if file_record.scan_status != "clean":
        return False

    if not file_record.checksum:
        return False

    try:
        path = _storage_path(file_record.storage_key)

        if not path.is_file():
            return False

        actual_checksum = _sha256_file(path)

        if not hmac.compare_digest(
            file_record.checksum,
            actual_checksum,
        ):
            logger.warning(
                "File checksum mismatch (file_id=%s).",
                file_record.id,
            )
            return False

    except (OSError, ValueError):
        logger.warning(
            "File integrity check failed (file_id=%s).",
            file_record.id,
        )
        return False

    if is_admin:
        return True

    if user is None:
        return False

    user_id = getattr(user, "id", None)

    if not user_id:
        return False

    # Regular User ownership check.
    user_table = getattr(
        getattr(user, "__table__", None),
        "name",
        None,
    )

    if (
        user_table == "users"
        and file_record.owner_id is not None
        and str(file_record.owner_id) == str(user_id)
    ):
        return True

    # Coder permission check.
    if not isinstance(user, CoderUser):
        return False

    if getattr(user, "status", None) != "active":
        return False

    if project_request is None:
        project_request = _get_project_request(file_record)

    if not project_request:
        return False

    if (
        getattr(project_request, "attachment_file_id", None)
        != file_record.id
    ):
        return False

    from app.services.access import active_grants_query

    grant = (
        active_grants_query(user.id)
        .filter(
            RequestAccessGrant.project_request_id
            == project_request.id
        )
        .first()
    )

    return grant is not None


def _legacy_attachment_path(attachment_path):
    """Resolve an old attachment filename safely."""

    if (
        not isinstance(attachment_path, str)
        or not attachment_path
        or "/" in attachment_path
        or "\\" in attachment_path
        or attachment_path in {".", ".."}
    ):
        raise ValueError("Invalid legacy attachment path.")

    storage_key = f"requests/{attachment_path}"

    return storage_key, _storage_path(storage_key)


def backfill_files():
    """
    Convert old ProjectRequest attachments into File records.

    This operation is idempotent:
    - Existing linked files are not duplicated.
    - Existing storage keys are reused.
    - Checksums are verified.
    - Pending files can be retried.
    """

    if not hasattr(ProjectRequest, "attachment_file_id"):
        raise RuntimeError(
            "ProjectRequest.attachment_file_id must be added "
            "before running flask backfill-files."
        )

    stats = {
        "converted": 0,
        "already_linked": 0,
        "missing": 0,
        "checksum_mismatch": 0,
        "failed": 0,
    }

    requests = ProjectRequest.query.filter(
        ProjectRequest.attachment_path.isnot(None)
    ).all()

    for project_request in requests:

        try:
            storage_key, path = _legacy_attachment_path(
                project_request.attachment_path
            )

            if not path.is_file():
                stats["missing"] += 1

                logger.warning(
                    "Legacy attachment is missing "
                    "(project_request_id=%s).",
                    project_request.id,
                )
                continue

            actual_checksum = _sha256_file(path)
            size_bytes = path.stat().st_size

            with db.session.begin_nested():

                # Reuse the existing association when possible.
                if project_request.attachment_file_id:
                    linked_file = db.session.get(
                        File,
                        project_request.attachment_file_id,
                    )
                else:
                    linked_file = None

                if linked_file:
                    if linked_file.storage_key != storage_key:
                        logger.warning(
                            "Existing file association differs from "
                            "legacy attachment (project_request_id=%s).",
                            project_request.id,
                        )
                        stats["failed"] += 1
                        continue

                    file_record = linked_file
                    stats["already_linked"] += 1

                else:
                    file_record = File.query.filter_by(
                        storage_key=storage_key
                    ).first()

                    if file_record is None:
                        mime_type = (
                            mimetypes.guess_type(storage_key)[0]
                            or "application/octet-stream"
                        )

                        file_record = File(
                            owner_id=None,
                            storage_key=storage_key,
                            original_name=project_request.attachment_path,
                            mime_type=mime_type[:150],
                            size_bytes=size_bytes,
                            purpose=PROJECT_REQUEST_PURPOSE,
                            scan_status="pending",
                            checksum=actual_checksum,
                        )

                        db.session.add(file_record)
                        db.session.flush()

                    else:
                        stats["already_linked"] += 1

                # Verify any previously stored checksum.
                if file_record.checksum:
                    checksum_matches = hmac.compare_digest(
                        file_record.checksum,
                        actual_checksum,
                    )
                else:
                    file_record.checksum = actual_checksum
                    checksum_matches = True

                if not checksum_matches:
                    file_record.scan_status = "pending"
                    stats["checksum_mismatch"] += 1

                    logger.error(
                        "Backfill checksum mismatch (file_id=%s, "
                        "project_request_id=%s).",
                        file_record.id,
                        project_request.id,
                    )

                elif file_record.scan_status == "pending":
                    _scan_file(file_record, path)

                project_request.attachment_file_id = file_record.id

                if not linked_file:
                    stats["converted"] += 1

        except Exception as exc:
            stats["failed"] += 1

            logger.error(
                "Attachment backfill failed "
                "(project_request_id=%s, error_type=%s).",
                project_request.id,
                type(exc).__name__,
            )

    db.session.commit()

    return stats


def register_cli(app):
    """Register the backfill-files Flask CLI command."""

    if "backfill-files" in app.cli.commands:
        return

    @app.cli.command("backfill-files")
    def backfill_files_command():
        """Backfill legacy project request attachments."""

        stats = backfill_files()

        click.echo("Legacy attachment backfill completed.")
        click.echo(f"Converted: {stats['converted']}")
        click.echo(f"Already linked: {stats['already_linked']}")
        click.echo(f"Missing: {stats['missing']}")
        click.echo(f"Checksum mismatches: {stats['checksum_mismatch']}")
        click.echo(f"Failed: {stats['failed']}")
