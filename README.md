# CodeCrews (v2.5 Tooling & Shortcuts)

Modular Flask monolith for **CodeCrews** — connecting project delivery, verified Crews, Bid Teams, milestones, and student learning.

> Production branch: `MAIN` (see Master Project Blueprint v2.5 §2).

## Quick Start

### Linux / macOS / Git Bash / WSL (`make`)
```bash
make help        # List all available shortcuts
make setup       # Copy .env.example -> .env
make install     # Install dependencies (Flask, pytest, ruff, black, flake8, pre-commit)
make hooks       # Install pre-commit hooks
make check       # Run lint + format-check + pytest
make test-docker # Run pytest offline in Docker
make up          # Start dev Docker stack
```

### Windows PowerShell (`dev.ps1`)
```powershell
.\dev.ps1 help
.\dev.ps1 setup
.\dev.ps1 lint
.\dev.ps1 ruff
.\dev.ps1 ruff-fix
.\dev.ps1 format
.\dev.ps1 test
.\dev.ps1 test-docker
```

## Linting & Formatting (TDR v2.5 §1)

| Tool | Config | Command (`make` / `dev.ps1`) |
| --- | --- | --- |
| **Ruff** (lint + format) | [`pyproject.toml`](pyproject.toml) | `make ruff`, `make ruff-fix` |
| **Flake8** | [`.flake8`](.flake8) | `make flake8`, `make lint` |
| **Black** | [`pyproject.toml`](pyproject.toml) | `make format`, `make format-check` |
| **pre-commit** | [`.pre-commit-config.yaml`](.pre-commit-config.yaml) | `make hooks`, `make hooks-run` |

## Common v2.5 Shortcuts

- **Database / Alembic (TDR v2.5 §13):** `make db-upgrade`, `make db-downgrade`, `make db-migrate MSG="..."`, `make db-heads`, `make db-current`, `make db-backup`
- **Testing & Gates (TDR v2.5 §10):** `make test`, `make test-docker`, `make test-authz`, `make test-money`, `make test-e2e`, `make test-cov`, `make ci-local`
- **Seeding & CLI:** `make seed`, `make seed-admin`, `make seed-demo`, `make reconcile-payments`, `make purge-unverified`, `make move-attachments`
- **Docker Prod:** `make prod-config`, `make prod-build`, `make prod-up`, `make prod-down`, `make prod-logs`
- **Git / Cleanup:** `make status`, `make tags`, `make clean`

## GitHub Actions Workflows

- [`.github/workflows/ci.yml`](.github/workflows/ci.yml): runs on PRs and pushes (`MAIN`, `main`, `phase*`, `task-*`, `m*/*`). Executes Ruff/Flake8/Black checks, optional single-head Alembic verification, `pytest`, Docker Compose validation, and Docker image build.
- [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml): deploys `MAIN`/`main` to the production VPS.

*(Note: Style checks in CI currently run as advisory baselines while pre-existing unused imports / long lines are cleaned up in a dedicated PR; syntax/undefined-name checks `E9,F63,F7,F82` are strictly blocking.)*
