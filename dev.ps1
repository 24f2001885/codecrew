<#
.SYNOPSIS
    CodeCrews v2.5 PowerShell shortcut runner (Windows companion to Makefile).
    Aligned with TDR v2.5 §1, §9, §10, §13 & Master Project Blueprint v2.5 §2.

.EXAMPLE
    .\dev.ps1 help
    .\dev.ps1 ruff
    .\dev.ps1 ruff-fix
    .\dev.ps1 lint
    .\dev.ps1 lint-ci
    .\dev.ps1 format
    .\dev.ps1 test
    .\dev.ps1 test-docker
    .\dev.ps1 up
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Task = "help",

    [Parameter(Position = 1)]
    [string]$Message = ""
)

$ErrorActionPreference = "Stop"

function Show-Help {
    Write-Host "`nCodeCrews v2.5 Shortcuts (Windows PowerShell)" -ForegroundColor Cyan
    Write-Host "Usage: .\dev.ps1 <task> [arg]`n"
    $tasks = @(
        @("setup",              "Copy .env.example to .env if missing"),
        @("install",            "pip install -r requirements.txt (ruff, black, flake8, pre-commit, pytest)"),
        @("hooks",              "Install pre-commit git hooks"),
        @("hooks-run",          "Run pre-commit hooks on all files"),
        @("ruff",               "Run Ruff linter"),
        @("ruff-fix",           "Auto-fix Ruff lint issues and format with Ruff"),
        @("flake8",             "Run Flake8 linter"),
        @("lint",               "Run Ruff + Flake8"),
        @("lint-ci",            "Run blocking CI lint gate (E9, F63, F7, F82)"),
        @("format",             "Format code with Ruff and Black"),
        @("format-check",       "Check formatting without modifying files"),
        @("check",              "Run lint + format-check + pytest"),
        @("test",               "Run pytest locally"),
        @("test-docker",        "Run pytest offline in Docker (docker-compose.test.yml)"),
        @("test-authz",         "Run authorisation matrix & role-guard tests"),
        @("test-money",         "Run money/escrow/payment tests"),
        @("build",              "Build dev Docker images"),
        @("up",                 "Start dev Docker stack"),
        @("down",               "Stop dev Docker stack"),
        @("ps",                 "Show running Docker containers"),
        @("logs",               "Follow Docker logs"),
        @("db-upgrade",         "Run flask db upgrade in Docker"),
        @("db-downgrade",       "Run flask db downgrade in Docker"),
        @("db-migrate <msg>",   "Run flask db migrate -m <msg> in Docker"),
        @("db-heads",           "Check Alembic migration heads"),
        @("seed",               "Run python seed.py --sample --coder"),
        @("purge-unverified",   "Purge unverified coder applications past TTL"),
        @("move-attachments",   "Move legacy request attachments to private storage"),
        @("prod-config",        "Validate docker-compose.prod.yml"),
        @("status",             "Show concise git status and recent commits"),
        @("clean",              "Remove cache directories (__pycache__, .pytest_cache, .ruff_cache)")
    )
    foreach ($row in $tasks) {
        Write-Host ("  {0,-20} {1}" -f $row[0], $row[1])
    }
    Write-Host ""
}

switch ($Task.ToLowerInvariant()) {
    "help"             { Show-Help }
    "setup"            { if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env from .env.example" } else { Write-Host ".env already exists" } }
    "install"          { python -m pip install -r requirements.txt }
    "hooks"            { python -m pre_commit install }
    "hooks-run"        { python -m pre_commit run --all-files }
    "ruff"             { python -m ruff check . }
    "ruff-fix"         { python -m ruff check --fix .; python -m ruff format . }
    "flake8"           { python -m flake8 }
    "lint"             { python -m ruff check .; python -m flake8 }
    "lint-ci"          { python -m ruff check --select=E9,F63,F7,F82 . }
    "format"           { python -m ruff format .; python -m black . }
    "format-check"     { python -m ruff format --check .; python -m black --check . }
    "check"            { python -m ruff check .; python -m flake8; python -m ruff format --check .; python -m black --check .; python -m pytest }
    "test"             { python -m pytest }
    "test-docker"      { docker compose -f docker-compose.test.yml run --rm web pytest }
    "test-authz"       {
        if (Test-Path tests\authz) { docker compose -f docker-compose.test.yml run --rm web pytest tests/authz }
        else { python -m pytest tests/test_authorization_matrix.py tests/test_role_guards.py tests/test_access_grants.py }
    }
    "test-money"       {
        if (Test-Path tests\money) { docker compose -f docker-compose.test.yml run --rm web pytest tests/money }
        else { python -m pytest tests/test_escrow_payments.py }
    }
    "build"            { docker compose build }
    "up"               { docker compose up -d }
    "down"             { docker compose down }
    "ps"               { docker compose ps }
    "logs"             { docker compose logs -f }
    "db-upgrade"       { docker compose exec web flask db upgrade }
    "db-downgrade"     { docker compose exec web flask db downgrade }
    "db-migrate"       {
        if (-not $Message) { throw 'Usage: .\dev.ps1 db-migrate "your message"' }
        docker compose exec web flask db migrate -m $Message
    }
    "db-heads"         {
        if (Test-Path migrations) { docker compose -f docker-compose.test.yml run --rm web flask db heads }
        else { Write-Host "No migrations/ directory yet (planned for P6B / Alembic baseline)." }
    }
    "seed"             { python seed.py --sample --coder }
    "purge-unverified" { $env:FLASK_APP = "wsgi:app"; python -m flask purge-unverified-applications }
    "move-attachments" { $env:FLASK_APP = "wsgi:app"; python -m flask move-request-attachments }
    "prod-config"      { docker compose -f docker-compose.prod.yml config --quiet; Write-Host "docker-compose.prod.yml is valid" }
    "status"           { git status -sb; Write-Host ""; git log -n 5 --oneline --decorate }
    "clean"            {
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue .pytest_cache, .ruff_cache, htmlcov, .coverage
        Get-ChildItem -Recurse -Directory -Filter __pycache__ | Where-Object { $_.FullName -notmatch '\\\.venv\\' } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Recurse -File -Include *.pyc, *.pyo | Where-Object { $_.FullName -notmatch '\\\.venv\\' } | Remove-Item -Force -ErrorAction SilentlyContinue
        Write-Host "Cleaned cache files."
    }
    default            { Write-Host "Unknown task: $Task" -ForegroundColor Red; Show-Help; exit 1 }
}
