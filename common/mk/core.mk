# Core make plumbing: loads .env, includes the topic makefiles, prints help.

REPO_TOP := $(shell git rev-parse --show-toplevel 2>/dev/null || pwd)
MK_DIR   := $(REPO_TOP)/common/mk

.DEFAULT_GOAL := help

# Optional local overrides (e.g. REDDWARF_CHAT_MODEL=qwen2.5:7b), exported to recipes.
# Lines are KEY=value (an optional leading `export` and surrounding quotes are allowed).
ENV_FILE := $(REPO_TOP)/.env
ifneq (,$(wildcard $(ENV_FILE)))
ENV_KEYS := $(shell sed -n 's/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}\([A-Za-z_][A-Za-z0-9_]*\)=.*/\2/p' $(ENV_FILE))
$(foreach k,$(ENV_KEYS),$(eval $(k) := $(shell sed -n 's/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}$(k)=//p' $(ENV_FILE) | tail -1 | sed -e 's/^"\(.*\)"[[:space:]]*$$/\1/' -e "s/^'\(.*\)'[[:space:]]*$$/\1/")))
export $(ENV_KEYS)
endif

include $(MK_DIR)/reddwarf.mk
include $(MK_DIR)/git.mk
include $(MK_DIR)/specify.mk

.PHONY: help jq
help: ## Show all make targets
	@echo "Red Dwarf LLM — \"Everybody's dead, Dave.\""
	@echo
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[32m%-26s\033[0m %s\n", $$1, $$2}'

jq: ## Check that jq is installed
	@command -v jq >/dev/null 2>&1 || { echo "jq is not installed: https://jqlang.github.io/jq/"; exit 1; }
	@echo "jq is installed."
