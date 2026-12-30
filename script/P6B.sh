#!/usr/bin/env bash
# P6B.sh - CodeCrews bridge phase (v1 core -> v2.5 foundation)
# Actions: start | <name>_submit | integration (Abhishek only)
# Usage:
#   Interactive:     bash script/P6B.sh
#   Non-interactive: bash script/P6B.sh <name> <action>
#                    e.g. bash script/P6B.sh abhishek start
#                         bash script/P6B.sh astha astha_submit
#                         bash script/P6B.sh abhishek integration
#
# Required tools: git, docker (with Compose v2), and an "origin" remote.
# Optional host tools: make (falls back to docker compose directly if absent),
#   pre-commit (hooks in .pre-commit-config.yaml).
# Container dev tools (run via Makefile.p6b / docker compose): ruff, flake8,
#   black, pytest, pytest-cov, hypothesis, flask (Alembic db checks).
# Full command cheat sheet: see script/DEV_TOOLS_GUIDE.md.

set -euo pipefail

MAIN_BRANCH="${MAIN_BRANCH:-MAIN}"
PHASE="phase6b"
MEMBERS=(abhishek harshlata astha aayush)
MERGE_ORDER=(harshlata astha aayush abhishek)
MARK="P6B-SEED-""UNIMPLEMENTED"

say()      { printf '\n==> %s\n' "$*"; }
warn()     { printf '\nWARN: %s\n' "$*" >&2; }
die()      { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
have_ref() { git rev-parse -q --verify "$1" >/dev/null 2>&1; }

require_clean() {
  local dirty
  dirty="$(git status --porcelain | grep -vE '^\?\? (P6B\.sh|script/|\.p6b-logs/)' || true)"
  [ -z "$dirty" ] || die "Commit your work first. Uncommitted:
$dirty"
}

current_round() {
  if git ls-remote --exit-code --tags origin refs/tags/p6b-round1 >/dev/null 2>&1; then echo 2; else echo 1; fi
}
my_branch() { echo "task-$1-${PHASE}-r$2"; }
done_tag()  { echo "p6b-r$2-$1-complete"; }
list_file() { echo "docs/prompts/p6b/r$2/$1.files"; }

is_member() {
  local target="$1" m
  for m in "${MEMBERS[@]}"; do
    [ "$m" = "$target" ] && return 0
  done
  return 1
}

# ---------------------------------------------------------------- tooling
# Real (not seeded) files: submit and integration cannot run without them.
# Each is written only if it does not exist.
# Versions match src/requirements.txt so pip never hits a version conflict.
write_tooling() {
  if [ ! -e requirements-dev.txt ]; then
    cat > requirements-dev.txt <<'EOF'
# CodeCrews v2.5 dev/test/lint tools (aligned with requirements.txt & TDR v2.5)
ruff==0.7.2
flake8==7.1.1
black==24.8.0
pre-commit==4.0.1
pytest==8.3.2
pytest-flask==1.3.0
pytest-cov>=5.0,<6.0
hypothesis>=6.100,<7.0
EOF
  fi

  if [ ! -e Dockerfile.p6b ]; then
    cat > Dockerfile.p6b <<'EOF'
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt requirements-dev.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/requirements-dev.txt

WORKDIR /src
EOF
  fi

  if [ ! -e docker-compose.p6b.yml ]; then
    cat > docker-compose.p6b.yml <<'EOF'
name: codecrew-p6b
# Offline test stack: the internal network has no outbound access.
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: cc
      POSTGRES_PASSWORD: cc
      POSTGRES_DB: cc_test
    tmpfs:
      - /var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U cc -d cc_test"]
      interval: 2s
      retries: 30

  valkey:
    image: valkey/valkey:8-alpine
    healthcheck:
      test: ["CMD", "valkey-cli", "ping"]
      interval: 2s
      retries: 30

  test:
    build:
      context: .
      dockerfile: Dockerfile.p6b
    volumes:
      - ".:/src"
    depends_on:
      db:
        condition: service_healthy
      valkey:
        condition: service_healthy
    environment:
      FLASK_APP: wsgi:app
      FLASK_ENV: testing
      SECRET_KEY: test-only-secret-key
      WTF_CSRF_SECRET_KEY: test-only-csrf-key
      DATABASE_URL: postgresql://cc:cc@db:5432/cc_test
      TEST_DATABASE_URL: postgresql://cc:cc@db:5432/cc_test
      REDIS_URL: redis://valkey:6379/0
      MAIL_SUPPRESS_SEND: "true"
      SESSION_COOKIE_SECURE: "false"
      PYTHONDONTWRITEBYTECODE: "1"

networks:
  default:
    internal: true
EOF
  fi

  if [ ! -e Makefile.p6b ]; then
    cat > Makefile.p6b <<'EOF'
# CodeCrews P6B Offline Docker Tooling Makefile
# Uses repository configs: pyproject.toml (ruff, black) and .flake8 (flake8).

DC      = docker compose -f docker-compose.p6b.yml
RUN     = $(DC) run --rm test
PYTEST  = pytest -q -p no:cacheprovider

FILES     ?=
NEW_FILES ?=
MOD_FILES ?=
FILE      ?=

.PHONY: help build lint-ci ruff flake8 black-check format-check lint fix format \
        test-file test-collect test-existing test test-cov test-authz test-money \
        migrate-check down

help:
	@echo "P6B Offline Docker Targets:"
	@echo "  build          Build P6B test Docker image"
	@echo "  lint-ci        Blocking fatal Ruff checks (E9,F63,F7,F82) on FILES"
	@echo "  ruff           Run Ruff check on FILES (default: .)"
	@echo "  flake8         Run Flake8 check on FILES (default: .)"
	@echo "  black-check    Check Black formatting on FILES (default: .)"
	@echo "  format-check   Check Ruff format + Black on FILES (default: .)"
	@echo "  lint           Strict Ruff/Flake8/Black on NEW_FILES, advisory on MOD_FILES"
	@echo "  fix            Auto-fix Ruff issues + format with Ruff & Black on FILES"
	@echo "  format         Format FILES with Ruff format and Black"
	@echo "  test-file      Run single pytest file (FILE=tests/p6b/test_...py)"
	@echo "  test-collect   Collect-only check for FILE"
	@echo "  test-existing  Run all tests ignoring tests/p6b"
	@echo "  test           Run full pytest suite offline against Postgres + Valkey"
	@echo "  test-cov       Run pytest with coverage report for app/"
	@echo "  test-authz     Run authorisation matrix & role-guard tests"
	@echo "  test-money     Run money/payment tests"
	@echo "  migrate-check  Upgrade empty DB, verify 1 head, test downgrade/upgrade"
	@echo "  down           Stop containers and remove volumes"

build:
	$(DC) build test

lint-ci:
	$(if $(strip $(FILES)),$(RUN) ruff check --no-cache --select=E9,F63,F7,F82 $(FILES),@echo "No changed Python files for lint-ci")

ruff:
	$(RUN) ruff check --no-cache $(if $(strip $(FILES)),$(FILES),.)

flake8:
	$(RUN) flake8 $(if $(strip $(FILES)),$(FILES),.)

black-check:
	$(RUN) black --check $(if $(strip $(FILES)),$(FILES),.)

format-check:
	$(RUN) sh -c 'ruff format --check --no-cache $(if $(strip $(FILES)),$(FILES),.) && black --check $(if $(strip $(FILES)),$(FILES),.)'

lint:
	@if [ -n "$(strip $(NEW_FILES))" ]; then \
		echo "--> Strict checks (Ruff + Flake8 + Ruff-Format + Black) on NEW files:"; \
		$(RUN) sh -c 'ruff check --no-cache $(NEW_FILES) && flake8 $(NEW_FILES) && ruff format --check --no-cache $(NEW_FILES) && black --check $(NEW_FILES)'; \
	else \
		echo "--> No newly created Python files for strict lint."; \
	fi
	@if [ -n "$(strip $(MOD_FILES))" ]; then \
		echo "--> Advisory full style report on MODIFIED existing files:"; \
		$(RUN) sh -c 'ruff check --no-cache $(MOD_FILES) || true; flake8 $(MOD_FILES) || true; black --check $(MOD_FILES) || true'; \
	fi

fix:
	$(RUN) sh -c 'ruff check --fix --no-cache $(if $(strip $(FILES)),$(FILES),.) && ruff format --no-cache $(if $(strip $(FILES)),$(FILES),.) && black $(if $(strip $(FILES)),$(FILES),.)'

format:
	$(RUN) sh -c 'ruff format --no-cache $(if $(strip $(FILES)),$(FILES),.) && black $(if $(strip $(FILES)),$(FILES),.)'

test-file:
	@test -n "$(strip $(FILE))" || (echo "Usage: make -f Makefile.p6b test-file FILE=tests/p6b/test_file.py" && exit 1)
	$(RUN) $(PYTEST) $(FILE)

test-collect:
	@test -n "$(strip $(FILE))" || (echo "Usage: make -f Makefile.p6b test-collect FILE=tests/p6b/test_file.py" && exit 1)
	$(RUN) $(PYTEST) --collect-only $(FILE)

test-existing:
	$(RUN) $(PYTEST) tests --ignore=tests/p6b

test:
	$(RUN) $(PYTEST) tests

test-cov:
	$(RUN) pytest -q -p no:cacheprovider --cov=app --cov-report=term-missing tests

test-authz:
	$(RUN) sh -c 'if [ -d tests/authz ]; then $(PYTEST) tests/authz; else $(PYTEST) tests/test_authorization_matrix.py tests/test_role_guards.py tests/test_access_grants.py; fi'

test-money:
	$(RUN) sh -c 'if [ -d tests/money ]; then $(PYTEST) tests/money; else $(PYTEST) tests/test_escrow_payments.py; fi'

migrate-check:
	$(DC) down -v
	$(RUN) sh -c ' \
		if [ ! -d migrations/versions ] || [ -z "$$(ls -A migrations/versions 2>/dev/null)" ]; then \
			echo "No Alembic migration revisions yet — skipping migrate-check."; \
			exit 0; \
		fi; \
		flask db upgrade && \
		HEADS=$$(flask db heads | grep -c "(head)" || true) && \
		echo "Alembic head count: $$HEADS" && \
		test "$$HEADS" -eq 1 && \
		flask db downgrade -1 && \
		flask db upgrade \
	'

down:
	$(DC) down -v
EOF
  fi
}

mk() {
  if command -v make >/dev/null 2>&1; then
    make --no-print-directory -f Makefile.p6b "$@"
    return
  fi

  # Pure-Bash fallback when GNU Make is not installed (e.g., default Git Bash / WSL)
  local target="${1:-help}" arg files="" new_files="" mod_files="" file=""
  shift || true
  for arg in "$@"; do
    case "$arg" in
      FILES=*)     files="${arg#FILES=}" ;;
      NEW_FILES=*) new_files="${arg#NEW_FILES=}" ;;
      MOD_FILES=*) mod_files="${arg#MOD_FILES=}" ;;
      FILE=*)      file="${arg#FILE=}" ;;
    esac
  done

  local dc=(docker compose -f docker-compose.p6b.yml)
  local run=("${dc[@]}" run --rm test)
  local pytest_cmd=(pytest -q -p no:cacheprovider)

  case "$target" in
    build)
      "${dc[@]}" build test
      ;;
    lint-ci)
      if [ -n "${files// /}" ]; then
        # shellcheck disable=SC2086
        "${run[@]}" ruff check --no-cache --select=E9,F63,F7,F82 $files
      else
        echo "No changed Python files for lint-ci"
      fi
      ;;
    lint)
      if [ -n "${new_files// /}" ]; then
        echo "--> Strict checks (Ruff + Flake8 + Ruff-Format + Black) on NEW files:"
        "${run[@]}" sh -c "ruff check --no-cache $new_files && flake8 $new_files && ruff format --check --no-cache $new_files && black --check $new_files"
      else
        echo "--> No newly created Python files for strict lint."
      fi
      if [ -n "${mod_files// /}" ]; then
        echo "--> Advisory full style report on MODIFIED existing files:"
        "${run[@]}" sh -c "ruff check --no-cache $mod_files || true; flake8 $mod_files || true; black --check $mod_files || true"
      fi
      ;;
    test-file)
      [ -n "$file" ] || die "Missing FILE=... for test-file"
      "${run[@]}" "${pytest_cmd[@]}" "$file"
      ;;
    test-collect)
      [ -n "$file" ] || die "Missing FILE=... for test-collect"
      "${run[@]}" "${pytest_cmd[@]}" --collect-only "$file"
      ;;
    test-existing)
      "${run[@]}" "${pytest_cmd[@]}" tests --ignore=tests/p6b
      ;;
    test)
      "${run[@]}" "${pytest_cmd[@]}" tests
      ;;
    migrate-check)
      "${dc[@]}" down -v
      "${run[@]}" sh -c '
        if [ ! -d migrations/versions ] || [ -z "$(ls -A migrations/versions 2>/dev/null)" ]; then
          echo "No Alembic migration revisions yet — skipping migrate-check."
          exit 0
        fi
        flask db upgrade &&
        HEADS=$(flask db heads | grep -c "(head)" || true) &&
        echo "Alembic head count: $HEADS" &&
        test "$HEADS" -eq 1 &&
        flask db downgrade -1 &&
        flask db upgrade
      '
      ;;
    down)
      "${dc[@]}" down -v
      ;;
    *)
      die "Fallback target '$target' requires GNU Make. Install it (WSL: sudo apt install -y make | Windows: winget install GnuWin32.Make)."
      ;;
  esac
}

base_ref() {
  if have_ref refs/remotes/origin/"$PHASE"; then echo "origin/$PHASE"
  elif have_ref refs/remotes/origin/"$MAIN_BRANCH"; then echo "origin/$MAIN_BRANCH"
  elif have_ref refs/tags/v1-core; then echo "v1-core"
  else echo "HEAD"
  fi
}

changed_py() {
  git diff --name-only --diff-filter=AM "$(base_ref)"...HEAD -- '*.py' \
    | grep -v '^migrations/' | tr '\n' ' ' || true
}

new_py() {
  git diff --name-only --diff-filter=A "$(base_ref)"...HEAD -- '*.py' \
    | grep -v '^migrations/' | tr '\n' ' ' || true
}

mod_py() {
  git diff --name-only --diff-filter=M "$(base_ref)"...HEAD -- '*.py' \
    | grep -v '^migrations/' | tr '\n' ' ' || true
}

# ---------------------------------------------------------------- seeding
# seed <member> <round> <path>   (prompt text on stdin)
# Never overwrites: for an existing file the prompt goes under docs/prompts/.
seed() {
  local who="$1" round="$2" path="$3" body target full
  body="$(cat)"
  full="PROMPT FOR LLM IMPLEMENTATION
File: $path   (owner: $who, phase P6B round $round)

$body

DEBUGGING: add a module logger (or a clear flash/console message in templates).
Log each failure with context. Never log passwords, tokens or file contents.

OFFLINE DOCKER TEST CASES: cover the behaviour above in your P6B test file.
No network calls. Mail stays suppressed. Keep all existing tests passing."

  if [ -e "$path" ]; then
    target="docs/prompts/p6b/r$round/$path.prompt.md"
    mkdir -p "$(dirname "$target")"
    printf '# CHANGE an existing file - do not rewrite it from scratch\n\n%s\n' "$full" > "$target"
    echo "MODIFY  $path   (instructions: $target)" >> "$(list_file "$who" "$round")"
  else
    mkdir -p "$(dirname "$path")"
    case "$path" in
      *.html) printf '{# %s\n%s\n#}\n' "$MARK" "$full" > "$path" ;;
      *.css)  printf '/* %s\n%s\n*/\n' "$MARK" "$full" > "$path" ;;
      *)      { echo "# $MARK"; printf '%s\n' "$full" | sed 's/^/# /'; } > "$path" ;;
    esac
    echo "CREATE  $path" >> "$(list_file "$who" "$round")"
  fi
}

# ------------------------- Round 1: foundation (nothing existing switched off)
seed_harshlata_1() {
  local p=harshlata r=1
  seed $p $r app/models/user.py <<'EOF'
Table users: id String(36), email unique on lower(), username unique, display_name,
password_hash nullable, status (invited|unverified|active|suspended|closed),
email_verified_at, age_confirmed_at, session_version default 1,
totp_secret_encrypted, last_login_at, created_at, updated_at.
EOF
  seed $p $r app/models/user_role.py <<'EOF'
Table user_roles: user_id FK users, role (buyer|coder|student|admin) with CHECK,
unique(user_id, role), partial unique(role) where role='admin'.
EOF
  seed $p $r app/models/profiles.py <<'EOF'
buyer_profiles, coder_profiles, student_profiles, each one-to-one with users (TDR 4.1).
EOF
  seed $p $r app/models/auth_token.py <<'EOF'
auth_tokens: user_id, purpose (verify|reset|invite), token_hash unique, expires_at, used_at.
EOF
  seed $p $r app/models/audit_log.py <<'EOF'
Append-only audit_logs: actor_id string (no FK), action, target_type, target_id,
summary, details JSON, ip_address, created_at.
EOF
  seed $p $r app/models/__init__.py <<'EOF'
Also import the new models so Alembic sees them. Keep every existing import.
Then generate ONE additive migration (flask db migrate). Do not drop admin_users.
If the repo has no committed migration yet, create the v1 baseline revision first.
EOF
  seed $p $r app/services/auth.py <<'EOF'
register(), verify_email(), authenticate(), issue_token(), consume_token().
Tokens: 32 random bytes, stored hashed, single use. 18+ declaration required.
No route is switched over in this round.
EOF
  seed $p $r tests/p6b/test_harshlata_r1.py <<'EOF'
Test models, constraints (second admin fails, duplicate email fails), token single
use and expiry, and register/authenticate. Use fixtures from tests/conftest.py.
EOF
}

seed_astha_1() {
  local p=astha r=1
  seed $p $r requirements.txt <<'EOF'
Add redis, rq, rq-scheduler, pyotp, cryptography at pinned versions. Remove nothing
(keep ruff, black, flake8, pre-commit, pytest, pytest-flask).
EOF
  seed $p $r app/config.py <<'EOF'
Add REDIS_URL, MAX_FILE_BYTES (5 MB), PRIVATE_UPLOAD_FOLDER (keep if present),
CLAMAV_HOST, TOTP_ENCRYPTION_KEY, BASE_URL. Raise MAX_CONTENT_LENGTH to 25 MB
ONLY after uploads use MAX_FILE_BYTES for the per-file check.
EOF
  seed $p $r app/services/uploads.py <<'EOF'
Use MAX_FILE_BYTES for the per-file size limit. Keep the current signatures.
EOF
  seed $p $r app/services/private_files.py <<'EOF'
Use MAX_FILE_BYTES for the per-file size limit. Keep the current signatures.
EOF
  seed $p $r app/jobs/queue.py <<'EOF'
get_queue() and enqueue(job, *args) with retry. In testing, run jobs synchronously
so no worker is needed.
EOF
  seed $p $r app/jobs/mail.py <<'EOF'
send_mail_job() with three retries, using the existing mailer. Do not switch
callers over until round 2.
EOF
  seed $p $r app/services/scan.py <<'EOF'
scan(path) returning clean|infected, with a ClamAV backend and a fake backend for tests.
EOF
  seed $p $r tests/p6b/test_astha_r1.py <<'EOF'
Test per-file limit, queue in testing mode, mail job retry and the fake scanner.
EOF
}

seed_aayush_1() {
  local p=aayush r=1
  seed $p $r app/static/css/tokens.css <<'EOF'
CSS variables: amber #ffbd39, green #a0f669, loader #F96D00, background #000,
body #999, light text #212529, sidebar #111, spacing 4/8/12/16/24/32/48.
Dark text on amber and green fills.
EOF
  seed $p $r app/templates/shells/utility.html <<'EOF'
Utility shell (sidebar, top bar, breadcrumb, content block) with a role label.
Variants: coder (4px green strip and "Coder" pill), buyer, student. No parallax.
EOF
  seed $p $r app/templates/partials/ui_macros.html <<'EOF'
Macros status_badge, form_field, empty_state, private_note. Status is never colour only.
EOF
  seed $p $r tests/p6b/test_aayush_r1.py <<'EOF'
Render each shell variant and macro with a Flask test request context. Check labels,
the Coder pill and that tokens.css defines every variable listed above.
EOF
}

seed_abhishek_1() {
  local p=abhishek r=1
  seed $p $r tests/p6b/test_integration_r1.py <<'EOF'
Integration tests for the merged round: every v1 public and admin page still returns
its old status; new tables exist after migration; admin_users still present;
uploads respect MAX_FILE_BYTES; utility shell renders. These may fail on your own
branch; they must pass at integration.
EOF
  seed $p $r docs/prompts/p6b/r1/baseline_checklist.md <<'EOF'
Record: v1 row counts per table, a sanitised database copy, attachment checksums,
and screenshots of each admin page.
EOF
}

# ------------------------------------------------ Round 2: switch and finish
seed_harshlata_2() {
  local p=harshlata r=2
  seed $p $r app/services/migrate_admin.py <<'EOF'
Idempotent CLI command "flask move-admin": copy the admin_users row into users with
the same id and password_hash, role admin, email from ADMIN_SEED_EMAIL. Keep
admin_users for rollback. Fail loudly if the email is missing.
EOF
  seed $p $r app/__init__.py <<'EOF'
User loader on users with get_id "user:<id>:<session_version>"; reject non-active
users. Register accounts, buyer, coder, student and files blueprints, and the
move-admin command.
EOF
  seed $p $r app/security/decorators.py <<'EOF'
Add roles_required(*roles). Keep super_admin_required as an alias so existing admin
routes work. Remove the CoderUser branch.
EOF
  seed $p $r app/security/totp.py <<'EOF'
Admin TOTP with encrypted secret and single-use recovery codes.
EOF
  seed $p $r app/routes/auth.py <<'EOF'
Admin sign-in uses users and a TOTP step. Reset uses auth_tokens. Keep /admin/login.
EOF
  seed $p $r app/routes/accounts.py <<'EOF'
/register, /verify/<token>, /login, /logout, /forgot-password,
/reset-password/<token>, /accept-invite/<token>. Admin cannot register.
Generic reply on forgot password.
EOF
  seed $p $r app/routes/coder.py <<'EOF'
/coder/dashboard, /coder/profile, /coder/showcase (own group only, else 404),
/coder/opportunities (granted requests only, allow-list fields).
EOF
  seed $p $r app/routes/buyer.py <<'EOF'
Blueprint with /buyer/dashboard only, buyer role.
EOF
  seed $p $r app/routes/student.py <<'EOF'
Blueprint with /student/dashboard only, student role.
EOF
  seed $p $r app/models/access_grant.py <<'EOF'
request_access_grants (TDR 4.2) with partial unique active grant. Add
project_requests.internal_notes and members.user_id. Generate one migration.
EOF
  seed $p $r app/services/access.py <<'EOF'
granted_request_for_coder() returning an allow-list dict; never internal_notes.
EOF
  seed $p $r tests/p6b/test_harshlata_r2.py <<'EOF'
Test move-admin twice, old "admin:" cookie is anonymous, TOTP, registration flow,
role isolation, cross-group edit 404, revoked and expired grants 404.
EOF
}

seed_astha_2() {
  local p=astha r=2
  seed $p $r app/models/file.py <<'EOF'
files table (TDR 4.6) with owner_id FK users. Add project_requests.attachment_file_id.
Generate one migration on top of the current single head.
EOF
  seed $p $r app/models/notification.py <<'EOF'
notifications and notification_preferences (skill alerts default off). One migration.
EOF
  seed $p $r app/services/files.py <<'EOF'
store(), can_download(), and idempotent "flask backfill-files" for old attachments,
verifying checksums. Infected or pending files are not downloadable.
EOF
  seed $p $r app/routes/files.py <<'EOF'
Blueprint files_bp: GET /files/<id>, permission check, attachment disposition,
nosniff, 404 when not allowed.
EOF
  seed $p $r app/services/mailer.py <<'EOF'
Queue mail through app/jobs/mail.py. A mail failure never rolls back data.
EOF
  seed $p $r app/services/notify.py <<'EOF'
notify(user, type, title, link) plus opt-in check for skill alerts.
EOF
  seed $p $r docker-compose.yml <<'EOF'
Add worker, scheduler, valkey, clamav, mailhog and PostgreSQL for development.
EOF
  seed $p $r .env.example <<'EOF'
Add every new variable with a safe placeholder. No real secrets.
EOF
  seed $p $r tests/p6b/test_astha_r2.py <<'EOF'
Test backfill twice, download permissions, infected file blocked, queued mail,
alerts off by default.
EOF
}

seed_aayush_2() {
  local p=aayush r=2 page
  for page in register check_email verify_result login forgot reset accept_invite totp; do
    seed $p $r "app/templates/accounts/$page.html" <<'EOF'
Screen per UI plan v2.5 section 4.1. Labelled fields, role="alert" errors, CSRF token,
works at 390px. Consent and 18+ boxes start unticked.
EOF
  done
  for page in coder/dashboard coder/profile coder/showcase coder/showcase_form \
              coder/opportunities coder/opportunity buyer/dashboard student/dashboard; do
    seed $p $r "app/templates/$page.html" <<'EOF'
Extend shells/utility.html. Use the shared macros, empty states, and the privacy note
on opportunity screens. Tables stack below md.
EOF
  done
  seed $p $r app/templates/partials/navbar.html <<'EOF'
Add "Join as a Coder" (outlined, /register?role=coder) and "Sign in". Keep all links.
EOF
  seed $p $r tests/p6b/test_aayush_r2.py <<'EOF'
Render every new template with fixture data; check labels, CSRF field and nav links.
EOF
}

seed_abhishek_2() {
  local p=abhishek r=2
  seed $p $r tests/p6b/test_integration_r2.py <<'EOF'
Full journeys: register, verify, sign in for each role; admin with TOTP; old
attachment opens for admin only; no private file under /static/; authorization
matrix over app.url_map; v1 regression. May fail on your own branch.
EOF
  seed $p $r docs/prompts/p6b/r2/release_checklist.md <<'EOF'
Rehearse on a copy of real data: upgrade, move-admin, backfill-files, row counts,
checksums, rollback. Record results before merging to MAIN.
EOF
}

# ---------------------------------------------------------------- actions
init_phase() {
  say "Creating $PHASE from $MAIN_BRANCH"
  git checkout -q "$MAIN_BRANCH"
  git pull -q --ff-only origin "$MAIN_BRANCH"
  have_ref refs/tags/v1-core || git tag -a v1-core -m "v1 core complete"
  git checkout -q -B "$PHASE"
  write_tooling
  say "Checking the v1 baseline (existing tests)"
  mk build
  if ! mk test; then
    mk down || true
    read -r -p "Existing tests FAIL on the baseline. Continue anyway? (yes/no) " ans
    [ "$ans" = yes ] || die "Fix $MAIN_BRANCH first, then delete the local $PHASE branch and rerun."
  fi
  mk down
  git add requirements-dev.txt Dockerfile.p6b docker-compose.p6b.yml Makefile.p6b
  [ -f script/P6B.sh ] && git add script/P6B.sh
  [ -f P6B.sh ] && git add P6B.sh
  git commit -q -m "P6B: shared tooling and script"
  git push -q -u origin "$PHASE" v1-core
}

do_start() {
  local who="$1" round branch test_file
  require_clean
  git fetch -q origin --tags
  if ! have_ref "refs/remotes/origin/$PHASE"; then
    [ "$who" = abhishek ] || die "Abhishek must run 'start' first."
    init_phase
    git fetch -q origin
  fi
  round="$(current_round)"
  branch="$(my_branch "$who" "$round")"

  if have_ref "refs/heads/$branch"; then
    git checkout -q "$branch"
    say "Branch $branch already exists. Nothing was re-seeded."
  elif have_ref "refs/remotes/origin/$branch"; then
    git checkout -q -b "$branch" --track "origin/$branch"
  else
    git checkout -q --no-track -b "$branch" "origin/$PHASE"
    write_tooling
    mkdir -p "$(dirname "$(list_file "$who" "$round")")"
    : > "$(list_file "$who" "$round")"
    "seed_${who}_${round}"
    prepare_logs
    git add -A -- . ':!P6B.sh' ':!script/P6B.sh'
    git commit -q -m "P6B r$round seed: $who"
  fi

  if [ "$who" = abhishek ]; then
    test_file="tests/p6b/test_integration_r$round.py"
  else
    test_file="tests/p6b/test_${who}_r$round.py"
  fi

  say "$who - round $round - branch $branch. Your files:"
  cat "$(list_file "$who" "$round")"
  cat <<EOF

WHAT TO DO
  1. Build each file above from the prompt inside it (MODIFY: read the prompt file).
  2. Replace the whole seed comment in each CREATE file with your code.
  3. Lint & format before committing (Ruff + Flake8 + Black):
       make -f Makefile.p6b fix FILES="path/to/your_file.py"
       make hooks-run        # optional: run pre-commit hooks on host
  4. git add -A && git commit -m "P6B r$round: your message"
  5. bash script/P6B.sh $who ${who}_submit

TEST & LINT ONLY (no push):
  make -f Makefile.p6b build
  make -f Makefile.p6b ruff FILES="path/to/your_file.py"
  make -f Makefile.p6b flake8 FILES="path/to/your_file.py"
  make -f Makefile.p6b format-check FILES="path/to/your_file.py"
  make -f Makefile.p6b test-file FILE=$test_file
  make -f Makefile.p6b test-cov
EOF
}

step() {
  local label="$1"; shift
  say "$label"
  if ! "$@" 2>&1 | tee ".p6b-logs/last.log"; then
    mk down >/dev/null 2>&1 || true
    die "$label FAILED. Errors are above and in .p6b-logs/last.log. Nothing was pushed.
Fix, commit, and run the same option again."
  fi
}

prepare_logs() {
  mkdir -p .p6b-logs
  grep -qxF '.p6b-logs/' .git/info/exclude 2>/dev/null || echo '.p6b-logs/' >> .git/info/exclude
}

do_submit() {
  local who="$1" round branch tag list left="" kind path
  git fetch -q origin --tags
  round="$(current_round)"
  branch="$(my_branch "$who" "$round")"
  tag="$(done_tag "$who" "$round")"
  have_ref "refs/heads/$branch" || die "No branch $branch. Run 'start' first."
  require_clean
  git checkout -q "$branch"
  list="$(list_file "$who" "$round")"

  while read -r kind path _; do
    [ "$kind" = CREATE ] || continue
    [ -f "$path" ] || { left+="  missing: $path"$'\n'; continue; }
    if grep -q "$MARK" "$path"; then left+="  still a seed: $path"$'\n'; fi
  done < "$list"
  [ -z "$left" ] || die "Unfinished files:
$left"

  prepare_logs
  step "Build test image" mk build
  step "Ruff critical checks (blocking)" mk lint-ci FILES="$(changed_py)"
  step "Lint & format (Ruff + Flake8 + Black)" mk lint NEW_FILES="$(new_py)" MOD_FILES="$(mod_py)"
  if [ "$who" = abhishek ]; then
    step "Integration tests can be collected" mk test-collect FILE="tests/p6b/test_integration_r$round.py"
    step "Existing tests" mk test-existing
  else
    step "Your P6B tests" mk test-file FILE="tests/p6b/test_${who}_r$round.py"
    step "Full test suite" mk test
  fi
  mk down >/dev/null 2>&1 || true
  require_clean

  git tag -f -a "$tag" -m "P6B round $round complete: $who" >/dev/null
  git push -u --atomic origin "$branch" "+refs/tags/$tag" || die "Push failed. Check your GitHub access, then submit again."
  say "ALL CHECKS & TESTS PASSED. Pushed $branch with tag $tag. Your round $round task is done."
}

do_integration() {
  local round m tag int missing="" ans
  require_clean
  git fetch -q origin --tags --force
  have_ref "refs/remotes/origin/$PHASE" || die "Run 'start' first."
  round="$(current_round)"
  if git ls-remote --exit-code --tags origin refs/tags/p6b-round2 >/dev/null 2>&1; then die "Both rounds are already integrated."; fi

  for m in "${MEMBERS[@]}"; do
    tag="$(done_tag "$m" "$round")"
    if ! have_ref "refs/tags/$tag"; then missing+="  $m (no tag $tag)"$'\n'; continue; fi
    if have_ref "refs/remotes/origin/$(my_branch "$m" "$round")" &&
       [ "$(git rev-parse "$tag^{commit}")" != "$(git rev-parse "origin/$(my_branch "$m" "$round")")" ]; then
      missing+="  $m (pushed new commits after the tested tag - submit again)"$'\n'
    fi
  done
  [ -z "$missing" ] || die "Round $round is not ready:
$missing"

  int="integration-$PHASE-r$round"
  say "Round $round: merging tested work into a fresh $int"
  git checkout -q --no-track -B "$int" "origin/$PHASE"
  for m in "${MERGE_ORDER[@]}"; do
    tag="$(done_tag "$m" "$round")"
    echo "    merging $m ($tag)"
    if ! git merge -q --no-ff -m "P6B r$round: merge $m" "$tag"; then
      echo "Conflicting files:"; git diff --name-only --diff-filter=U
      git merge --abort
      die "Merge conflict with $m. That person merges origin/$PHASE (plus the earlier
branches) into their branch, resolves, commits and submits again."
    fi
  done

  prepare_logs
  if grep -rl \
      --exclude-dir=.git \
      --exclude-dir=.p6b-logs \
      --exclude-dir=.pytest_cache \
      --exclude-dir=.ruff_cache \
      --exclude-dir=__pycache__ \
      --exclude=P6B.sh \
      "$MARK" . ; then
    die "The files above are still unimplemented seeds."
  fi

  step "Build test image" mk build
  step "Ruff critical checks (all phase changes)" mk lint-ci FILES="$(changed_py)"
  step "Lint & format (Ruff + Flake8 + Black)" mk lint NEW_FILES="$(new_py)" MOD_FILES="$(mod_py)"
  step "Migrations: upgrade empty DB, 1 head, downgrade/upgrade" mk migrate-check
  step "All tests including integration" mk test
  mk down >/dev/null 2>&1 || true
  require_clean

  git checkout -q -B "$PHASE" "$int"
  git tag -f -a "p6b-round$round" -m "P6B round $round integrated"
  git push --atomic origin "$PHASE" "refs/tags/p6b-round$round"
  say "Round $round integrated, tested and pushed to $PHASE."

  if [ "$round" = 1 ]; then
    echo "Everyone now runs 'start' again to get their round 2 branch."
    return
  fi
  cat <<EOF

Before $MAIN_BRANCH: finish docs/prompts/p6b/r2/release_checklist.md (rehearsal on a
copy of real data). Automated tests only used an empty database.
EOF
  read -r -p "Type MERGE to merge $PHASE into $MAIN_BRANCH now: " ans
  if [ "$ans" != MERGE ]; then
    echo "Not merged. Later: git checkout $MAIN_BRANCH && git pull && git merge --no-ff $PHASE && git tag v2-bridge && git push origin $MAIN_BRANCH v2-bridge"
    return
  fi
  git checkout -q "$MAIN_BRANCH"
  git pull -q --ff-only origin "$MAIN_BRANCH"
  git merge -q --no-ff -m "P6B: merge bridge phase" "$PHASE" || { git merge --abort; die "Conflict with $MAIN_BRANCH. Resolve by hand."; }
  step "Final test run on $MAIN_BRANCH" mk test
  mk down >/dev/null 2>&1 || true
  git tag -a v2-bridge -m "v2.5 bridge complete"
  git push --atomic origin "$MAIN_BRANCH" refs/tags/v2-bridge
  say "Phase P6B is complete: $MAIN_BRANCH pushed with tag v2-bridge."
}

main() {
  local tool who="${1:-}" action="${2:-}" actions
  for tool in git docker; do
    command -v "$tool" >/dev/null || die "$tool is not installed."
  done
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 ('docker compose') is not available."
  if ! command -v make >/dev/null 2>&1; then
    warn "make is not installed — using built-in docker compose fallback. (Optional install: WSL 'sudo apt install -y make' | Windows 'winget install GnuWin32.Make')"
  fi
  if ! command -v pre-commit >/dev/null 2>&1; then
    warn "pre-commit is not installed on host (optional). Install with: pip install pre-commit && pre-commit install"
  fi

  cd "$(git rev-parse --show-toplevel 2>/dev/null || die 'Run inside the git repository.')"
  git remote get-url origin >/dev/null 2>&1 || die "No 'origin' remote."

  if [ -z "$who" ]; then
    PS3="Select your name (number): "
    select who in "${MEMBERS[@]}"; do [ -n "$who" ] && break; echo "Choose 1-4."; done
  fi
  is_member "$who" || die "Unknown member '$who'. Choose one of: ${MEMBERS[*]}"

  if [ -z "$action" ]; then
    actions=(start "${who}_submit")
    [ "$who" = abhishek ] && actions+=(integration)
    PS3="Select an action (number): "
    select action in "${actions[@]}"; do [ -n "$action" ] && break; echo "Invalid choice."; done
  fi

  case "$action" in
    start)          do_start "$who" ;;
    "${who}_submit") do_submit "$who" ;;
    integration)
      [ "$who" = abhishek ] || die "Only abhishek can run 'integration'."
      do_integration
      ;;
    *) die "Unknown action '$action'. Expected: start | ${who}_submit$( [ "$who" = abhishek ] && echo ' | integration' )" ;;
  esac
}

main "$@"; exit
