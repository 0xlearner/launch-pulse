# launch-pulse — common tasks. Run `make help`.
SHELL := /bin/bash
MODE ?= daily
SOURCES ?= reddit,tiktok
DBT := uv run dbt --project-dir transform --profiles-dir transform

.PHONY: help setup lint test demo ingest ingest-dry fixtures check-storage transform docs dashboard all clean

help: ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n",$$1,$$2}'

setup: ## Install Python deps + pre-commit hooks
	uv sync
	uv run pre-commit install

lint: ## ruff + sqlfluff
	uv run ruff check .
	uv run ruff format --check .

test: ## Python unit tests (no network)
	uv run pytest -q

demo: ## Full pipeline on committed sample data — no accounts needed
	STORAGE_BACKEND=local LOCAL_DATA_DIR=./sample_data $(DBT) build
	@echo "TODO(phase 3+): export marts + build dashboard"

ingest-dry: ## Print Actor inputs + cost estimate, no Apify calls
	uv run launch-pulse ingest --mode $(MODE) --sources $(SOURCES) --dry-run

ingest: ## Run Apify Actors (uses YOUR APIFY_TOKEN)
	uv run launch-pulse ingest --mode $(MODE) --sources $(SOURCES)

fixtures: ## Live fixture run (≈$0.05, YOUR account) + anonymise into sample_data/
	BUDGET_PROFILE=fixture uv run launch-pulse ingest --mode fixture
	rm -rf sample_data/raw sample_data/_manifests
	uv run launch-pulse make-fixtures

check-storage: ## Verify local/R2 storage end to end
	uv run launch-pulse check-storage

transform: ## dbt build (models + tests)
	$(DBT) build

docs: ## dbt docs (lineage graph)
	$(DBT) docs generate

dashboard: ## Build Evidence dashboard
	cd dashboard && npm ci && npm run sources && npm run build

all: ingest transform docs dashboard ## Everything

clean: ## Remove local build state
	rm -rf transform/target transform/logs dashboard/build .pytest_cache .ruff_cache
