PY ?= python
YEARS ?= 2024 2025 2026

.PHONY: install pipeline dbt docs report test lint

install:
	$(PY) -m pip install -e ".[dev]"

pipeline:     ## téléchargement + extraction + dbt build + rapport
	$(PY) -m carburants.pipeline --years $(YEARS)

dbt:          ## ne relance que les transformations et les tests dbt
	$(PY) -m carburants.pipeline --skip-extract --skip-report

docs:         ## documentation dbt (lineage) sur http://localhost:8080
	cd dbt && dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir .

report:
	$(PY) -m carburants.report

test:
	$(PY) -m pytest -q

lint:
	ruff check src tests && ruff format --check src tests
