# CodeCrews v2.5 Makefile — Developer, Lint, Test, Docker & Ops Shortcuts
# Aligned with TDR v2.5 §1, §9, §10, §13 & Master Project Blueprint v2.5 §2, §3.2
#
# Run `make` or `make help` to list all available targets.

.DEFAULT_GOAL := help

VENV_DIR     ?= .venv
VENV_PYTHON  := $(if $(wildcard $(VENV_DIR)/Scripts/python.exe),$(VENV_DIR)/Scripts/python.exe,$(VENV_DIR)/bin/python)
HOST_PYTHON  := $(shell command -v python3.12 2>/dev/null || command -v python3.13 2>/dev/null || command -v python3 2>/dev/null || command -v python 2>/dev/null || echo python3)
PYTHON       ?= $(if $(wildcard $(VENV_PYTHON)),$(VENV_PYTHON),$(HOST_PYTHON))
COMPOSE      ?= docker compose
COMPOSE_TEST ?= docker compose -f docker-compose.test.yml
COMPOSE_PROD ?= docker compose -f docker-compose.prod.yml
COMPOSE_P6B  ?= docker compose -f docker-compose.p6b.yml

# Prefer local Python tools when installed; otherwise fall back to the P6B Docker test container.
HAS_LOCAL_RUFF := $(shell $(PYTHON) -c "import ruff" 2>/dev/null && echo 1)
ifeq ($(HAS_LOCAL_RUFF),1)
PYTEST       ?= $(PYTHON) -m pytest
RUFF         ?= $(PYTHON) -m ruff
FLAKE8       ?= $(PYTHON) -m flake8
BLACK        ?= $(PYTHON) -m black
FLASK        ?= FLASK_APP=$(FLASK_APP) $(PYTHON) -m flask
else ifneq ($(wildcard docker-compose.p6b.yml),)
PYTEST       ?= $(COMPOSE_P6B) run --rm test pytest
RUFF         ?= $(COMPOSE_P6B) run --rm --no-deps test ruff
FLAKE8       ?= $(COMPOSE_P6B) run --rm --no-deps test flake8
BLACK        ?= $(COMPOSE_P6B) run --rm --no-deps test black
FLASK        ?= $(COMPOSE_P6B) run --rm test flask
else
PYTEST       ?= $(PYTHON) -m pytest
RUFF         ?= $(PYTHON) -m ruff
FLAKE8       ?= $(PYTHON) -m flake8
BLACK        ?= $(PYTHON) -m black
FLASK        ?= FLASK_APP=$(FLASK_APP) $(PYTHON) -m flask
endif

PRE_COMMIT   ?= $(shell command -v pre-commit 2>/dev/null || echo "$(PYTHON) -m pre_commit")
FLASK_APP    ?= wsgi:app

# Targets that should work both locally and inside Docker
.PHONY: help setup install hooks hooks-run \
	lint lint-ci ruff ruff-fix flake8 format format-check check \
	test test-docker test-authz test-money test-e2e test-cov ci-local \
	build up down restart ps logs logs-web shell \
	db-upgrade db-downgrade db-migrate db-heads db-current db-backup \
	seed seed-admin seed-demo reconcile-payments purge-unverified move-attachments \
	prod-config prod-build prod-up prod-down prod-logs \
	status tags clean

##@ General
help: ## Show this help message with all v2.5 shortcuts
	@awk 'BEGIN {FS = ":.*##"; printf "\n\033[1mCodeCrews v2.5 Shortcuts\033[0m\n\nUsage:\n  make \033[36m<target>\033[0m\n"} \
		/^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2 } \
		/^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } ' $(MAKEFILE_LIST)
	@echo ""

setup: ## Copy .env.example to .env if missing (TDR v2.5 §13)
	@if [ ! -f .env ]; then cp .env.example .env && echo "Created .env from .env.example"; else echo ".env already exists"; fi

install: ## Install Python dependencies into .venv (avoids PEP 668 system-Python errors)
	@if [ ! -d "$(VENV_DIR)" ]; then \
		echo "Creating virtual environment in $(VENV_DIR) using $(HOST_PYTHON)..."; \
		$(HOST_PYTHON) -m venv "$(VENV_DIR)"; \
	elif [ -L "$(VENV_DIR)/bin/python3" ]; then \
		VENV_VER=$$(basename "$$(ls -d $(VENV_DIR)/lib/python3.* 2>/dev/null | head -n 1)"); \
		if [ -n "$$VENV_VER" ] && command -v "$$VENV_VER" >/dev/null 2>&1; then \
			PY_CUR=$$($(VENV_DIR)/bin/python3 -c 'import sys; print(f"python{sys.version_info[0]}.{sys.version_info[1]}")' 2>/dev/null || true); \
			if [ "$$PY_CUR" != "$$VENV_VER" ]; then \
				echo "Repairing $(VENV_DIR)/bin/python3 -> $$(command -v $$VENV_VER)"; \
				ln -sf "$$(command -v $$VENV_VER)" "$(VENV_DIR)/bin/python3"; \
			fi; \
		fi; \
	fi
	@if [ -x "$(VENV_DIR)/Scripts/python.exe" ]; then \
		PY="$(VENV_DIR)/Scripts/python.exe"; \
	else \
		PY="$(VENV_DIR)/bin/python"; \
	fi; \
	if "$$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 13) else 1)'; then \
		echo "Python 3.13+ detected: using psycopg2-binary>=2.9.10 wheel alongside requirements.txt"; \
		"$$PY" -m pip install "psycopg2-binary>=2.9.10" && \
		grep -v '^psycopg2-binary==' requirements.txt | "$$PY" -m pip install -r /dev/stdin; \
	else \
		"$$PY" -m pip install -r requirements.txt; \
	fi

hooks: ## Install pre-commit git hooks (TDR v2.5 §1)
	$(PRE_COMMIT) install

hooks-run: ## Run all pre-commit hooks across the entire repo
	$(PRE_COMMIT) run --all-files

##@ Code Quality (Ruff, Flake8, Black)
ruff: ## Run Ruff linter across codebase
	$(RUFF) check .

ruff-fix: ## Auto-fix Ruff lint issues and format code with Ruff
	$(RUFF) check --fix .
	$(RUFF) format .

flake8: ## Run Flake8 linter using .flake8 config
	$(FLAKE8)

lint: ## Run Ruff + Flake8 lint checks
	$(RUFF) check .
	$(FLAKE8)

lint-ci: ## Run critical blocking lint gate (syntax, undefined names, fatal pyflakes)
	$(RUFF) check --select=E9,F63,F7,F82 .

format: ## Format Python code with Ruff formatter and Black
	$(RUFF) format .
	$(BLACK) .

format-check: ## Check formatting with Ruff and Black without modifying files
	$(RUFF) format --check .
	$(BLACK) --check .

check: lint format-check test ## Full local quality gate: lint + format-check + pytest

##@ Testing (Local & Offline Docker — TDR v2.5 §10, Blueprint §2)
test: ## Run pytest suite locally
	$(PYTEST)

test-docker: ## Run full pytest suite offline in Docker (TDR v2.5 §13)
	$(COMPOSE_TEST) run --rm web pytest

test-authz: ## Run authorisation matrix & role-guard tests (v2.5 authz gate)
	@if [ -d tests/authz ]; then \
		$(COMPOSE_TEST) run --rm web pytest tests/authz; \
	else \
		$(PYTEST) tests/test_authorization_matrix.py tests/test_role_guards.py tests/test_access_grants.py; \
	fi

test-money: ## Run money/escrow/payment tests (v2.5 money gate)
	@if [ -d tests/money ]; then \
		$(COMPOSE_TEST) run --rm web pytest tests/money; \
	else \
		$(PYTEST) tests/test_escrow_payments.py; \
	fi

test-e2e: ## Run Playwright E2E tests (when tests/e2e is added in P7+)
	@if [ -d tests/e2e ]; then \
		$(COMPOSE_TEST) run --rm web pytest tests/e2e; \
	else \
		echo "No tests/e2e directory yet (planned for P7+)."; \
	fi

test-cov: ## Run pytest with coverage report (requires pytest-cov)
	$(PYTEST) --cov=app --cov-report=term-missing

ci-local: lint-ci test-docker db-heads ## Run local CI gate mirroring GitHub Actions

##@ Docker Development Stack (TDR v2.5 §13)
build: ## Build dev Docker images
	$(COMPOSE) build

up: ## Start dev Docker stack in detached mode
	$(COMPOSE) up -d

down: ## Stop dev Docker stack
	$(COMPOSE) down

restart: ## Restart dev Docker stack
	$(COMPOSE) restart

ps: ## Show running Docker services
	$(COMPOSE) ps

logs: ## Follow logs for web and worker (if present)
	$(COMPOSE) logs -f

logs-web: ## Follow logs for web service only
	$(COMPOSE) logs -f web

shell: ## Open a shell inside the running web container
	$(COMPOSE) exec web /bin/bash

##@ Database & Migrations (TDR v2.5 §13)
db-upgrade: ## Apply pending Alembic migrations
	$(COMPOSE) exec web flask db upgrade

db-downgrade: ## Roll back one Alembic migration
	$(COMPOSE) exec web flask db downgrade

db-migrate: ## Create a new migration: make db-migrate MSG="add bids"
	@test -n "$(MSG)" || (echo "Usage: make db-migrate MSG=\"your message\"" && exit 1)
	$(COMPOSE) exec web flask db migrate -m "$(MSG)"

db-heads: ## Verify single Alembic migration head (commit gate)
	@if [ -d migrations ]; then \
		$(COMPOSE_TEST) run --rm web flask db heads; \
	else \
		echo "No migrations/ directory yet (created in P6B / Alembic baseline)."; \
	fi

db-current: ## Show current applied Alembic revision
	$(COMPOSE) exec web flask db current

db-backup: ## Dump PostgreSQL database to backups/ directory
	@mkdir -p backups
	$(COMPOSE_PROD) exec -T db pg_dump -U $${POSTGRES_USER:-codecrews} -d $${POSTGRES_DB:-codecrews} -F c > backups/db_$$(date +%Y%m%d_%H%M%S).dump
	@echo "Backup written to backups/"

##@ Seeding & Flask CLI Shortcuts (TDR v2.5 §13 + existing cli.py)
seed: ## Seed admin, sample groups/projects, and coder account (current seed.py)
	$(PYTHON) seed.py --sample --coder

seed-admin: ## Seed Admin user (uses flask seed-admin in v2.5 or seed.py fallback)
	@if $(FLASK) --help 2>/dev/null | grep -q "seed-admin"; then \
		$(COMPOSE) exec web flask seed-admin; \
	else \
		$(PYTHON) seed.py; \
	fi

seed-demo: ## Seed demo/sample data for development only
	@if $(FLASK) --help 2>/dev/null | grep -q "seed-demo"; then \
		$(COMPOSE) exec web flask seed-demo; \
	else \
		$(PYTHON) seed.py --sample --coder; \
	fi

reconcile-payments: ## Run payment reconciliation job (M8+ / TDR v2.5 §13)
	$(COMPOSE) exec web flask reconcile-payments

purge-unverified: ## Purge unverified coder applications past TTL (existing cli.py)
	$(FLASK) purge-unverified-applications

move-attachments: ## Move legacy request attachments to private storage (existing cli.py)
	$(FLASK) move-request-attachments

##@ Production Compose Shortcuts
prod-config: ## Validate docker-compose.prod.yml configuration
	$(COMPOSE_PROD) config --quiet && echo "docker-compose.prod.yml is valid"

prod-build: ## Build production Docker images
	$(COMPOSE_PROD) build

prod-up: ## Start production Docker stack
	$(COMPOSE_PROD) up -d --build

prod-down: ## Stop production Docker stack
	$(COMPOSE_PROD) down

prod-logs: ## Follow production container logs
	$(COMPOSE_PROD) logs -f web

##@ Git Workflow & Cleanup (Blueprint v2.5 §2)
status: ## Show concise git status, branch, and recent commits
	git status -sb
	@echo ""
	git log -n 5 --oneline --decorate

tags: ## List release tags (v1-core -> v2-bridge -> v2-marketplace -> v2-money -> v2-beta)
	git tag --sort=-creatordate

clean: ## Remove Python/test/lint cache directories and temp artifacts
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage
	find . -type d -name "__pycache__" -not -path "./.venv/*" -exec rm -rf {} +
	find . -type f \( -name "*.pyc" -o -name "*.pyo" \) -not -path "./.venv/*" -delete
	@echo "Cleaned cache files."
