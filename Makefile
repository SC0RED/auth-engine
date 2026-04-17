.PHONY: install lint lint-quick test test-e2e check check-all deploy cdk-synth cdk-diff cdk-deploy format security naming sonar review sync-template run dev run-unsafe dev-unsafe db-up db-down db-migrate db-rollback db-reset

# Colors for output
BLUE := \033[0;34m
YELLOW := \033[0;33m
RED := \033[0;31m
GREEN := \033[0;32m
NC := \033[0m # No Color

# ═══════════════════════════════════════════════════════════════════════════
# SETUP
# ═══════════════════════════════════════════════════════════════════════════

install: ## Install all dependencies
	uv sync --all-extras

# ═══════════════════════════════════════════════════════════════════════════
# LINTING & TYPE CHECKING
# ═══════════════════════════════════════════════════════════════════════════

lint-quick: ## Quick lint checks (ruff + pyright only) - used for dev server gate
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(BLUE)Running quick lint checks...$(NC)"
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	uv run ruff check src/ infra/
	uv run pyright src/ infra/
	@echo "$(GREEN)✅ Quick lint passed$(NC)"

lint: lint-quick ## Full lint checks (ruff + pyright + format check + vulture)
	uv run ruff format --check src/ infra/
	uv run vulture src/
	@echo "$(GREEN)✅ Full lint passed$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# TESTING
# ═══════════════════════════════════════════════════════════════════════════

test: ## Run tests with 93% coverage requirement
	uv run pytest --cov=src --cov=infra --cov-fail-under=93 --cov-report=term-missing --cov-report=xml tests/ infra_tests/

test-e2e: ## Run E2E tests against AWS dev environment
	uv run pytest tests/e2e/ -m e2e -v --tb=short --no-cov

# ═══════════════════════════════════════════════════════════════════════════
# SECURITY & NAMING CHECKS
# ═══════════════════════════════════════════════════════════════════════════

security: ## Run security checks (bandit + pip-audit)
	uv run bandit -r src/ --exclude '**/error_codes.py,**/events/catalog.py'
	uv run pip-audit

naming: ## Check naming conventions, abbreviations, imports, and skip comments
	@echo "$(BLUE)Checking naming conventions...$(NC)"
	uv run python scripts/check_naming_conventions.py
	uv run python scripts/check_abbreviations.py
	uv run python scripts/check_imports.py
	uv run python scripts/check_skip_comments.py
	scripts/check_branch_name.sh
	@echo "$(GREEN)✅ Naming checks passed$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# CODE QUALITY ANALYSIS
# ═══════════════════════════════════════════════════════════════════════════

sonar: ## Run SonarCloud analysis (pulls token from 1Password)
	@echo "$(BLUE)Running SonarCloud analysis...$(NC)"
	@echo "$(YELLOW)Fetching token from 1Password...$(NC)"
	@if ! command -v op &> /dev/null; then \
		echo "$(RED)Error: 1Password CLI not found$(NC)"; \
		echo "$(YELLOW)Install with: brew install --cask 1password-cli$(NC)"; \
		exit 1; \
	fi
	@if ! op account get &> /dev/null; then \
		echo "$(YELLOW)Signing in to 1Password...$(NC)"; \
		eval $$(op signin); \
	fi
	@SONAR_TOKEN=$$(op read "op://Engineering/SONAR_TOKEN/credential" 2>/dev/null) || { \
		echo "$(RED)Error: Could not read SONAR_TOKEN from 1Password$(NC)"; \
		echo "$(YELLOW)Make sure you have access to the Engineering vault$(NC)"; \
		exit 1; \
	}; \
	if command -v sonar-scanner >/dev/null 2>&1; then \
		echo "$(GREEN)Running analysis...$(NC)"; \
		SONAR_TOKEN=$$SONAR_TOKEN sonar-scanner; \
	else \
		echo "$(RED)sonar-scanner not installed$(NC)"; \
		echo "$(YELLOW)Install with: brew install sonar-scanner$(NC)"; \
		exit 1; \
	fi

# ═══════════════════════════════════════════════════════════════════════════
# AI CODE REVIEW
# ═══════════════════════════════════════════════════════════════════════════

review: ## AI code review via CodeRabbit (reviews uncommitted changes)
	@echo "$(BLUE)Running CodeRabbit AI review...$(NC)"
	@if ! command -v coderabbit &> /dev/null; then \
		echo "$(RED)Error: CodeRabbit CLI not found$(NC)"; \
		echo "$(YELLOW)Install with: brew install --cask coderabbit$(NC)"; \
		exit 1; \
	fi
	coderabbit review --plain --type uncommitted
	@echo "$(GREEN)✅ AI review passed$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# COMBINED CHECKS
# ═══════════════════════════════════════════════════════════════════════════

check-layer: ## Verify runtime deps are in the Lambda layer
	@echo "$(BLUE)Checking Lambda layer dependencies...$(NC)"
	uv run python scripts/check_layer_deps.py
	@echo "$(GREEN)✅ Layer dependency check passed$(NC)"

check: lint test security naming ## Run ALL checks (lint + test + security + naming)
	@echo "$(GREEN)✅ All local checks passed$(NC)"

check-all: check sonar review ## Run all checks including SonarCloud and AI review
	@echo "$(GREEN)✅ All checks passed (including SonarCloud and CodeRabbit)$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# FORMATTING
# ═══════════════════════════════════════════════════════════════════════════

format: ## Auto-fix lint issues and format code
	uv run ruff check --fix src/ infra/
	uv run ruff format src/ infra/
	@echo "$(GREEN)✅ Code formatted$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# CDK / INFRASTRUCTURE
# ═══════════════════════════════════════════════════════════════════════════

cdk-synth: ## Synthesize CDK CloudFormation templates
	cd infra && uv run cdk synth

cdk-diff: ## Show CDK deployment diff
	cd infra && uv run cdk diff

cdk-deploy: check cdk-synth ## Deploy CDK (requires all checks to pass)
	cd infra && uv run cdk deploy --require-approval never

deploy: cdk-deploy ## Alias for cdk-deploy

# ═══════════════════════════════════════════════════════════════════════════
# TEMPLATE SYNC
# ═══════════════════════════════════════════════════════════════════════════

sync-template: ## Pull latest changes from the upstream template repo
	@if ! git remote | grep -q template; then \
		echo "$(BLUE)Adding template remote...$(NC)"; \
		git remote add template git@github.com:App/template-python-repo.git; \
	fi
	@echo "$(BLUE)Fetching template changes...$(NC)"
	git fetch template
	@echo "$(BLUE)Merging template/development into current branch...$(NC)"
	git merge template/development --no-edit
	@echo "$(GREEN)✅ Template sync complete$(NC)"
	@echo "$(YELLOW)Review changes, resolve any conflicts, then commit and push.$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# DATABASE
# ═══════════════════════════════════════════════════════════════════════════

# Local dev database URL (docker-compose on port 5433)
LOCAL_DB_URL := postgresql+asyncpg://app:app@localhost:5433/app

db-up: ## Start local PostgreSQL via Docker
	@echo "$(BLUE)Starting local PostgreSQL...$(NC)"
	docker compose up -d postgres
	@echo "$(BLUE)Waiting for PostgreSQL to be ready...$(NC)"
	@until docker compose exec -T postgres pg_isready -U app -d app >/dev/null 2>&1; do sleep 1; done
	@echo "$(GREEN)✅ PostgreSQL running on localhost:5433$(NC)"

db-down: ## Stop local PostgreSQL
	@echo "$(BLUE)Stopping local PostgreSQL...$(NC)"
	docker compose down
	@echo "$(GREEN)✅ PostgreSQL stopped$(NC)"

db-migrate: ## Run database migrations (alembic upgrade head)
	@echo "$(BLUE)Running database migrations...$(NC)"
	DATABASE_URL="$(LOCAL_DB_URL)" uv run alembic upgrade head
	@echo "$(GREEN)✅ Migrations applied$(NC)"

db-rollback: ## Rollback last database migration (alembic downgrade -1)
	@echo "$(YELLOW)Rolling back last migration...$(NC)"
	DATABASE_URL="$(LOCAL_DB_URL)" uv run alembic downgrade -1
	@echo "$(GREEN)✅ Rollback complete$(NC)"

db-reset: ## Drop and recreate local database
	@echo "$(RED)Resetting local database...$(NC)"
	docker compose down -v
	$(MAKE) db-up
	DATABASE_URL="$(LOCAL_DB_URL)" uv run alembic upgrade head
	@echo "$(GREEN)✅ Database reset complete$(NC)"

db-seed: ## Seed a local internal admin user (requires db-up + db-migrate)
	@echo "$(BLUE)Seeding local admin user...$(NC)"
	DATABASE_URL="$(LOCAL_DB_URL)" uv run python scripts/seed_local.py

# ═══════════════════════════════════════════════════════════════════════════
# LOCAL QUICKSTART
# ═══════════════════════════════════════════════════════════════════════════

bootstrap: ## One-shot local setup: Docker DB + migrations + seed admin user
	@echo "$(BLUE)╔════════════════════════════════════════════════╗$(NC)"
	@echo "$(BLUE)║  Bootstrapping auth-engine local development  ║$(NC)"
	@echo "$(BLUE)╚════════════════════════════════════════════════╝$(NC)"
	$(MAKE) db-up
	$(MAKE) db-migrate
	$(MAKE) db-seed
	@echo ""
	@echo "$(GREEN)╔════════════════════════════════════════════════╗$(NC)"
	@echo "$(GREEN)║  ✅ Bootstrap complete!                         ║$(NC)"
	@echo "$(GREEN)╚════════════════════════════════════════════════╝$(NC)"
	@echo ""
	@echo "Start the dev server with:"
	@echo "  $(BLUE)make dev-local$(NC)"
	@echo ""

dev-local: ## Start dev server configured for local mode (no AWS)
	@echo "$(BLUE)Starting auth-engine in local mode on http://localhost:8100$(NC)"
	AUTH_PROVIDER=local \
	DATABASE_URL="$(LOCAL_DB_URL)" \
	JWT_SECRET_KEY=local-dev-secret-change-me \
	ENVIRONMENT=development \
	uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8100

# ═══════════════════════════════════════════════════════════════════════════
# HELP
# ═══════════════════════════════════════════════════════════════════════════

help: ## Show this help message
	@echo "Available targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(BLUE)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(YELLOW)Note: All secrets are pulled from 1Password on-demand$(NC)"
	@echo "$(YELLOW)No .env files needed!$(NC)"

# ═══════════════════════════════════════════════════════════════════════════
# ENFORCED DEV COMMANDS - Lint must pass before running
# ═══════════════════════════════════════════════════════════════════════════

run: lint-quick ## Run application (ENFORCED - lint must pass first)
	@echo ""
	@echo "$(GREEN)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(GREEN)✅ All checks passed - Starting application...$(NC)"
	@echo "$(GREEN)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	uv run python -m src.main

dev: lint-quick ## Run dev server with hot reload (ENFORCED - lint must pass first)
	@echo ""
	@echo "$(GREEN)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(GREEN)✅ All checks passed - Starting dev server...$(NC)"
	@echo "$(GREEN)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# ═══════════════════════════════════════════════════════════════════════════
# UNSAFE COMMANDS - Escape hatches (use only for debugging)
# ═══════════════════════════════════════════════════════════════════════════

run-unsafe: ## Run application WITHOUT checks (use only for debugging)
	@echo ""
	@echo "$(RED)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(RED)⚠️  WARNING: Running WITHOUT lint checks!$(NC)"
	@echo "$(RED)⚠️  Use this ONLY for debugging. Do not commit broken code.$(NC)"
	@echo "$(RED)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	uv run python -m src.main

dev-unsafe: ## Run dev server WITHOUT checks (use only for debugging)
	@echo ""
	@echo "$(RED)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(RED)⚠️  WARNING: Running WITHOUT lint checks!$(NC)"
	@echo "$(RED)⚠️  Use this ONLY for debugging. Do not commit broken code.$(NC)"
	@echo "$(RED)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
