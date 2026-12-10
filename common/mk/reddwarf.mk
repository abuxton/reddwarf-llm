# Red Dwarf LLM: environment, quality and run targets.
# Every target works from the repo root without activating a virtualenv.

PYTHON_VERSION ?= 3.12
VENV_DIR       := .venv
PY             := $(VENV_DIR)/bin/python
STAMP          := $(VENV_DIR)/.installed
UV             := $(shell command -v uv 2>/dev/null)

.PHONY: install test lint format clean distclean pre-commit-install pre-commit-run

install: $(STAMP) ## Create .venv (Python 3.12) and install the package + dev tools

$(STAMP): pyproject.toml
	@if [ -x "$(PY)" ] && [ "$$($(PY) -c 'import sys; print("%d.%d" % sys.version_info[:2])')" != "$(PYTHON_VERSION)" ]; then \
		echo "⚠ $(VENV_DIR) is not Python $(PYTHON_VERSION); recreating it"; rm -rf ./$(VENV_DIR); \
	fi
ifdef UV
	@[ -x "$(PY)" ] || uv venv -q -p $(PYTHON_VERSION) $(VENV_DIR)
	uv pip install -q -p $(PY) -e '.[dev]'
else
	@command -v python$(PYTHON_VERSION) >/dev/null 2>&1 || { echo "✗ Need uv (brew install uv) or python$(PYTHON_VERSION) on PATH"; exit 1; }
	@[ -x "$(PY)" ] || python$(PYTHON_VERSION) -m venv $(VENV_DIR)
	$(PY) -m pip install -q -e '.[dev]'
endif
	@touch $@
	@echo "✓ Environment ready ($(VENV_DIR))"

test: $(STAMP) ## Run the test suite with coverage
	$(PY) -m pytest

lint: $(STAMP) ## Lint (ruff) and type-check (mypy --strict) — channel your inner Rimmer
	$(PY) -m ruff check src tests scripts
	$(PY) -m mypy src

format: $(STAMP) ## Format code with black and isort — make it prettier than Cat
	$(PY) -m black src tests scripts
	$(PY) -m isort src tests scripts

clean: ## Remove caches and build artifacts (keeps .venv and data/)
	rm -rf ./.pytest_cache ./.mypy_cache ./.ruff_cache ./htmlcov ./.coverage ./dist ./build ./src/*.egg-info
	find ./src ./tests ./scripts -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
	@echo "✓ Clean as Lister's laundry (which is... not very clean)"

distclean: clean ## Also remove .venv and data/ (subtitles + database)
	rm -rf ./$(VENV_DIR) ./data

pre-commit-install: $(STAMP) ## Install pre-commit hooks
	$(VENV_DIR)/bin/pre-commit install

pre-commit-run: $(STAMP) ## Run pre-commit hooks on all files
	$(VENV_DIR)/bin/pre-commit run --all-files
