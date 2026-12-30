# P6B-SEED-UNIMPLEMENTED
# PROMPT FOR LLM IMPLEMENTATION
# File: tests/p6b/test_aayush_r1.py   (owner: aayush, phase P6B round 1)
#
# Render each shell variant and macro with a Flask test request context. Check labels,
# the Coder pill and that tokens.css defines every variable listed above.
#
# DEBUGGING: add a module logger (or a clear flash/console message in templates).
# Log each failure with context. Never log passwords, tokens or file contents.
#
# OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
# No network calls. Mail stays suppressed. Keep all existing tests passing.

import logging
from pathlib import Path

import pytest
from flask import render_template_string

logger = logging.getLogger(__name__)


# ==========================================
# 1. TEST CSS TOKENS
# ==========================================


def test_tokens_css_contains_required_variables(app):
    css_path = Path(app.root_path) / "static" / "css" / "tokens.css"

    assert css_path.exists(), "tokens.css file is missing"

    css = css_path.read_text(encoding="utf-8")

    required_values = [
        "#ffbd39",
        "#a0f669",
        "#F96D00",
        "#000000",
        "#999999",
        "#212529",
        "#111111",
        "4px",
        "8px",
        "12px",
        "16px",
        "24px",
        "32px",
        "48px",
    ]

    for value in required_values:
        assert value in css, f"Required CSS token missing: {value}"


# ==========================================
# 2. TEST SHELL VARIANTS
# ==========================================


@pytest.mark.parametrize(
    "role, expected_label",
    [
        ("coder", "CODER"),
        ("buyer", "BUYER"),
        ("student", "STUDENT"),
    ],
)
def test_utility_shell_variants(app, role, expected_label):
    try:
        with app.test_request_context("/"):
            html = render_template_string(
                """
                {% extends "shells/utility.html" %}

                {% block content %}
                    <p>Test Content</p>
                {% endblock %}
                """,
                role_variant=role,
            )

        assert expected_label in html

        assert "Test Content" in html

        assert "breadcrumb" in html

    except Exception:
        logger.exception(
            "Utility shell rendering failed for role: %s",
            role,
        )

        raise


# ==========================================
# 3. TEST CODER GREEN STRIP AND PILL
# ==========================================


def test_coder_shell_has_green_strip_and_pill(app):
    with app.test_request_context("/"):
        html = render_template_string(
            """
            {% extends "shells/utility.html" %}

            {% block content %}
                Coder Dashboard
            {% endblock %}
            """,
            role_variant="coder",
        )

    assert "coder-sidebar" in html

    assert "coder-pill" in html

    assert "Coder" in html


# ==========================================
# 4. TEST STATUS BADGE MACRO
# ==========================================


def test_status_badge_macro(app):
    with app.test_request_context("/"):
        html = render_template_string(
            """
            {% from "partials/ui_macros.html"
               import status_badge %}

            {{ status_badge('Active') }}
            """
        )

    assert "Active" in html

    assert "cc-status-badge" in html


# ==========================================
# 5. TEST FORM FIELD MACRO
# ==========================================


def test_form_field_macro(app):
    with app.test_request_context("/"):
        html = render_template_string(
            """
            {% from "partials/ui_macros.html"
               import form_field %}

            {{ form_field(
                'username',
                'Username',
                required=true,
                placeholder='Enter username'
            ) }}
            """
        )

    assert 'id="username"' in html

    assert "Username" in html

    assert "required" in html


# ==========================================
# 6. TEST EMPTY STATE MACRO
# ==========================================


def test_empty_state_macro(app):
    with app.test_request_context("/"):
        html = render_template_string(
            """
            {% from "partials/ui_macros.html"
               import empty_state %}

            {{ empty_state(
                'No Projects',
                'No projects available.'
            ) }}
            """
        )

    assert "No Projects" in html

    assert "No projects available." in html


# ==========================================
# 7. TEST PRIVATE NOTE MACRO
# ==========================================


def test_private_note_macro(app):
    with app.test_request_context("/"):
        html = render_template_string(
            """
            {% from "partials/ui_macros.html"
               import private_note %}

            {{ private_note(
                'Requester details are private.'
            ) }}
            """
        )

    assert "Requester details are private." in html

    assert "cc-private-note" in html

    assert 'role="note"' in html
