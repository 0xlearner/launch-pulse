# launch-pulse — common tasks. Run `make help`.
SHELL := /bin/bash
MODE ?= daily
SOURCES ?= reddit,tiktok
DBT_ARGS := --project-dir transform --profiles-dir transform
DBT = uv run dbt $(1) $(DBT_ARGS)
# Read .env when present; choose the dbt target + raw root from STORAGE_BACKEND (local | r2).
UV_ENV := uv run $(if $(wildcard .env),--env-file .env,)
# One id for every layer of a run (ingest → dbt → publish → export). CI sets it to the GitHub run id.
_RUN_ID := $(if $(GITHUB_RUN_ID),gh-$(GITHUB_RUN_ID)-$(or $(GITHUB_RUN_ATTEMPT),1),local-$(shell date -u +%Y%m%dT%H%M%SZ))
PIPELINE_RUN_ID ?= $(_RUN_ID)
export PIPELINE_RUN_ID
DBT_FROM_ENV = $(UV_ENV) sh -c 'case "$$STORAGE_BACKEND" in r2*)  export DBT_TARGET=r2 LP_RAW_ROOT="r2://$$R2_BUCKET";; *) export LP_RAW_ROOT="$${LOCAL_DATA_DIR:-data}";; esac; dbt $(1) $(DBT_ARGS)'

.PHONY: help setup lint test deps demo ingest ingest-dry fixtures check-storage transform freshness export snapshot docs summary dashboard dashboard-dev all clean

help: ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n",$$1,$$2}'

setup: ## Install Python deps + pre-commit hooks
	uv sync
	uv run pre-commit install

lint: deps ## ruff + sqlfluff (sqlfluff compiles the dbt project against sample_data)
	uv run ruff check .
	uv run ruff format --check .
	DBT_TARGET=local LP_RAW_ROOT=sample_data uv run sqlfluff lint transform/models

test: ## Python unit tests (no network)
	uv run pytest -q

deps: ## Install dbt packages
	$(call DBT,deps)

demo: deps ## dbt build on the committed sample data — no accounts needed
	DBT_TARGET=local LP_RAW_ROOT=sample_data $(call DBT,build)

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

transform: deps ## dbt build on your raw data (local or R2, per .env), then publish its run results
	$(call DBT_FROM_ENV,build); status=$$?; \
	$(UV_ENV) launch-pulse publish-dbt-artifacts || echo "warning: could not publish dbt results"; \
	exit $$status

freshness: ## dbt source freshness (warn > 36 h, error > 72 h since the last landed run)
	$(call DBT_FROM_ENV,source freshness)

export: ## Export mart + ops tables to Parquet under marts/ (local or R2)
	$(UV_ENV) launch-pulse export-marts

snapshot: ## Refresh the dashboard's data snapshot from the local warehouse (aggregates only, no post text)
	$(UV_ENV) launch-pulse export-marts --dest dashboard/snapshot --exclude fct_content

docs: deps ## dbt docs (lineage graph); also a single-file target/static_index.html
	$(call DBT_FROM_ENV,docs generate --static)

summary: ## Markdown summary of the last run (Actor runs, dbt results, rows per layer, freshness)
	$(UV_ENV) launch-pulse run-summary

dashboard: ## Build the Evidence dashboard from dashboard/snapshot (output: dashboard/build)
	cd dashboard && npm ci && rm -rf .evidence/template/static/data && npm run sources && npm run build

dashboard-dev: ## Evidence dev server with live reload
	cd dashboard && rm -rf .evidence/template/static/data && npm run sources && npm run dev

all: ingest transform export docs dashboard ## Everything

clean: ## Remove local build state
	rm -rf transform/target transform/logs dashboard/build .pytest_cache .ruff_cache
