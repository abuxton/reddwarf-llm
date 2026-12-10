# Red Dwarf LLM: environment, quality and run targets.
# Every target works from the repo root without activating a virtualenv.

PYTHON_VERSION ?= 3.12
VENV_DIR       := .venv
PY             := $(VENV_DIR)/bin/python
STAMP          := $(VENV_DIR)/.installed
UV             := $(shell command -v uv 2>/dev/null)
RD             := $(PY) -m reddwarf

# Models and data (override on the command line, in .env, or via REDDWARF_* env vars).
CHAT_MODEL     ?= $(or $(REDDWARF_CHAT_MODEL),qwen2.5:7b)
EMBED_MODEL    ?= $(or $(REDDWARF_EMBED_MODEL),nomic-embed-text)
SUBS_DIR       ?= $(or $(REDDWARF_SUBS_DIR),data/reddwarfsubs)
SUBS_REPO      ?= https://github.com/science-room/reddwarfsubs.git
export REDDWARF_CHAT_MODEL  := $(CHAT_MODEL)
export REDDWARF_EMBED_MODEL := $(EMBED_MODEL)
export REDDWARF_SUBS_DIR    := $(SUBS_DIR)
# BOOKENDS=1 (or yes/true) wraps answers in quotes; anything else, including 0, doesn't.
BOOKENDS_FLAG   = $(if $(filter 1 yes true YES TRUE True,$(BOOKENDS)),--bookends)
# The question for `make ask` reaches the CLI through the environment, never the shell line.
export Q

.PHONY: install test lint format clean distclean pre-commit-install pre-commit-run
.PHONY: setup ollama-check models data ingest index ask chat stats _require-q

setup: ## Everything: install, fetch subtitles, pull models, ingest, index
	@$(MAKE) --no-print-directory install
	@$(MAKE) --no-print-directory data
	@$(MAKE) --no-print-directory models
	@$(MAKE) --no-print-directory ingest
	@$(MAKE) --no-print-directory index
	@echo
	@echo "✓ Holly is online. Try:  make ask Q=\"Why does Rimmer hate gazpacho soup?\"   or   make chat"

# Checked over HTTP, so it also works where Ollama runs elsewhere (e.g. a devcontainer).
ollama-check: $(STAMP) ## Check that Ollama is reachable (at OLLAMA_HOST)
	@$(RD) check

# Uses the ollama CLI when present (progress bars), otherwise Ollama's HTTP API.
models: ollama-check ## Pull the chat and embedding models into Ollama
	@if command -v ollama >/dev/null 2>&1; then \
		ollama pull $(EMBED_MODEL) && ollama pull $(CHAT_MODEL); \
	else \
		$(RD) pull $(EMBED_MODEL) $(CHAT_MODEL); \
	fi

data: ## Fetch (or update) the Red Dwarf subtitles from science-room/reddwarfsubs
	@if [ -d "$(SUBS_DIR)/.git" ]; then \
		git -C "$(SUBS_DIR)" pull --ff-only -q; \
	elif [ -d "$(SUBS_DIR)" ] && [ -n "$$(ls -A "$(SUBS_DIR)")" ]; then \
		echo "✓ Using the subtitles already in $(SUBS_DIR) (not a git checkout, so not updated)"; \
		exit 0; \
	else \
		mkdir -p "$(dir $(SUBS_DIR))" && git clone --depth 1 -q $(SUBS_REPO) "$(SUBS_DIR)"; \
	fi; \
	echo "✓ Subtitles in $(SUBS_DIR) (from $(SUBS_REPO))"

ingest: $(STAMP) ## Load the subtitles into the local SQLite database
	$(RD) ingest

index: $(STAMP) ollama-check ## Embed the dialogue so it can be searched
	$(RD) index

_require-q:
	@[ -n "$$Q" ] || { echo 'Usage: make ask Q="Why does Rimmer hate gazpacho soup?"  [BOOKENDS=1]'; exit 2; }

ask: _require-q $(STAMP) ollama-check ## Ask Holly one question: make ask Q="..." [BOOKENDS=1]
	@$(RD) ask "$$Q" $(BOOKENDS_FLAG)

chat: $(STAMP) ollama-check ## Talk to Holly interactively [BOOKENDS=1]
	@$(RD) chat $(BOOKENDS_FLAG)

stats: $(STAMP) ## Show what's in the database
	@$(RD) stats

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
