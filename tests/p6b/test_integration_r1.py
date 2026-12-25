"""P6B Round 1 integration tests (owner: abhishek).

Verifies the merged foundation round (Harshlata + Astha + Aayush) without
breaking any v1 public or admin routes. Individual checks for teammates' r1
deliverables may fail on this branch before integration; all tests must pass
once round 1 is merged.

Offline only: no network calls, mail remains suppressed.
"""

import io
import logging
from pathlib import Path

import pytest
from flask import render_template
from sqlalchemy import inspect
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.services.private_files import RESUME_EXTENSIONS, save_private
from app.services.uploads import UploadError, save_upload

logger = logging.getLogger(__name__)

V1_PUBLIC_GET_ROUTES = [
    ("/", 200),
    ("/index", 301),
    ("/index.html", 301),
    ("/groups", 200),
    ("/members", 200),
    ("/projects", 200),
    ("/blogs", 200),
    ("/blog", 200),
    ("/request-project", 200),
    ("/request/find", 200),
    ("/join", 200),
    ("/join/thanks", 200),
    ("/sitemap.xml", 200),
    ("/robots.txt", 200),
    ("/api/groups", 200),
    ("/api/members", 200),
    ("/admin/login", 200),
    ("/coder/login", 200),
]

V1_ADMIN_GET_ROUTES = [
    "/admin/dashboard",
    "/admin/groups",
    "/admin/messages",
    "/admin/project-requests",
    "/admin/blog",
    "/admin/settings",
    "/admin/coders",
    "/admin/audit-log",
    "/admin/coder-applications",
]

V1_CORE_TABLES = {
    "admin_users",
    "groups",
    "members",
    "projects",
    "blog_posts",
    "contact_messages",
    "project_requests",
    "site_settings",
    "coder_users",
    "request_access_grants",
    "audit_logs",
    "coder_applications",
    "domain_alerts",
    "domain_alert_deliveries",
    "group_chat_messages",
    "project_offers",
    "project_discussion_messages",
    "project_milestones",
    "squad_reviews",
    "app_notifications",
    "project_payments",
}

P6B_R1_NEW_TABLES = {
    "users",
    "user_roles",
    "buyer_profiles",
    "coder_profiles",
    "student_profiles",
    "auth_tokens",
    "audit_logs",
}

REQUIRED_CSS_TOKENS = [
    "#ffbd39",
    "#a0f669",
    "#f96d00",
    "#000",
    "#999",
    "#212529",
    "#111",
]


@pytest.mark.parametrize("path,expected_status", V1_PUBLIC_GET_ROUTES)
def test_v1_public_routes_keep_status(client, path, expected_status):
    """Every v1 public page and API endpoint must still return its old status."""
    resp = client.get(path, follow_redirects=False)
    if resp.status_code != expected_status:
        logger.error(
            "Public route regression: path=%s expected=%s actual=%s location=%s",
            path,
            expected_status,
            resp.status_code,
            resp.headers.get("Location"),
        )
    assert resp.status_code == expected_status, f"{path} returned {resp.status_code}, expected {expected_status}"


@pytest.mark.parametrize("path", V1_ADMIN_GET_ROUTES)
def test_v1_admin_routes_redirect_when_anonymous(client, path):
    """v1 admin routes must redirect unauthenticated requests to login."""
    anon_resp = client.get(path, follow_redirects=False)
    if anon_resp.status_code != 302:
        logger.error(
            "Admin route auth guard regression: path=%s expected=302 actual=%s",
            path,
            anon_resp.status_code,
        )
    assert anon_resp.status_code == 302, f"Anonymous GET {path} returned {anon_resp.status_code}"


@pytest.mark.parametrize("path", V1_ADMIN_GET_ROUTES)
def test_v1_admin_routes_render_for_admin(logged_in_client, path):
    """v1 admin routes must return 200 for an authenticated admin."""
    auth_resp = logged_in_client.get(path, follow_redirects=False)
    if auth_resp.status_code != 200:
        logger.error(
            "Admin route regression: path=%s expected=200 actual=%s location=%s",
            path,
            auth_resp.status_code,
            auth_resp.headers.get("Location"),
        )
    assert auth_resp.status_code == 200, f"Authenticated GET {path} returned {auth_resp.status_code}"


def test_v1_tables_and_admin_users_preserved(app):
    """admin_users and all existing v1 tables must remain intact after round 1."""
    with app.app_context():
        tables = set(inspect(db.engine).get_table_names())
        missing = sorted(V1_CORE_TABLES - tables)
        if missing:
            logger.error("Missing v1 tables: %s (present=%s)", missing, sorted(tables))
        assert "admin_users" in tables, "admin_users table must not be dropped in P6B round 1"
        assert not missing, f"Missing expected v1 tables: {missing}"


def test_p6b_r1_new_tables_exist(app):
    """Harshlata's P6B r1 user, role, profile, token, and audit tables must exist."""
    with app.app_context():
        tables = set(inspect(db.engine).get_table_names())
        missing = sorted(P6B_R1_NEW_TABLES - tables)
        if missing:
            logger.error("Missing P6B r1 tables: %s (dialect=%s)", missing, db.engine.dialect.name)
        assert not missing, f"Missing P6B r1 tables after migration: {missing}"


def test_uploads_respect_max_file_bytes(app, tmp_path):
    """Astha's P6B r1 per-file limit must enforce MAX_FILE_BYTES on public and private uploads."""
    assert "MAX_FILE_BYTES" in app.config, "app.config must define MAX_FILE_BYTES"
    max_file_bytes = int(app.config["MAX_FILE_BYTES"])
    assert max_file_bytes > 0

    app.config["UPLOAD_FOLDER"] = str(tmp_path / "public")
    app.config["PRIVATE_UPLOAD_FOLDER"] = str(tmp_path / "private")
    # Ensure per-file MAX_FILE_BYTES is enforced independently of MAX_CONTENT_LENGTH.
    app.config["MAX_CONTENT_LENGTH"] = max_file_bytes * 5

    oversized = b"%PDF-" + (b"0" * max_file_bytes)
    small_pdf = b"%PDF-1.4\n%test\n%%EOF\n"

    with app.app_context():
        pub_over = FileStorage(stream=io.BytesIO(oversized), filename="big.pdf", content_type="application/pdf")
        with pytest.raises(UploadError):
            save_upload(pub_over, "resumes", "pdf")
            logger.error("save_upload accepted file exceeding MAX_FILE_BYTES=%d", max_file_bytes)

        priv_over = FileStorage(stream=io.BytesIO(oversized), filename="big.pdf", content_type="application/pdf")
        with pytest.raises(UploadError):
            save_private(priv_over, "requests", RESUME_EXTENSIONS)
            logger.error("save_private accepted file exceeding MAX_FILE_BYTES=%d", max_file_bytes)

        pub_ok = FileStorage(stream=io.BytesIO(small_pdf), filename="small.pdf", content_type="application/pdf")
        saved_pub = save_upload(pub_ok, "resumes", "pdf")
        assert saved_pub is not None

        priv_ok = FileStorage(stream=io.BytesIO(small_pdf), filename="small.pdf", content_type="application/pdf")
        saved_priv = save_private(priv_ok, "requests", RESUME_EXTENSIONS)
        assert saved_priv is not None


@pytest.mark.parametrize("role", ["coder", "buyer", "student"])
def test_utility_shell_renders_role_variants(app, role):
    """Aayush's P6B r1 utility shell must render cleanly for coder, buyer, and student roles."""
    with app.test_request_context("/"):
        try:
            html = render_template("shells/utility.html", role=role, role_label=role.capitalize())
        except Exception as exc:
            logger.error("Failed rendering shells/utility.html for role=%s: %s", role, exc)
            raise
    assert html.strip(), f"Rendered utility shell is empty for role={role}"
    if role == "coder":
        assert "Coder" in html, "Coder utility shell must include the 'Coder' pill/label"


def test_design_tokens_css_exists(app):
    """Aayush's P6B r1 tokens.css must exist and define all required palette values."""
    tokens_path = Path(app.root_path) / "static" / "css" / "tokens.css"
    if not tokens_path.is_file():
        logger.error("Missing design tokens stylesheet: path=%s", tokens_path)
    assert tokens_path.is_file(), f"Expected design tokens file at {tokens_path}"

    content = tokens_path.read_text(encoding="utf-8").lower()
    missing = [token for token in REQUIRED_CSS_TOKENS if token not in content]
    if missing:
        logger.error("Missing CSS token values in %s: %s", tokens_path, missing)
    assert not missing, f"tokens.css is missing required palette values: {missing}"
