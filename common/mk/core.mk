# Core make plumbing: loads .env, includes the topic makefiles, prints help.

REPO_TOP := $(shell git rev-parse --show-toplevel 2>/dev/null || pwd)
MK_DIR   := $(REPO_TOP)/common/mk

.DEFAULT_GOAL := help

# Optional local overrides (e.g. CHAT_MODEL=llama3.2:3b), exported to recipes.
# Lines are KEY=value. Allowed: a leading `export`, quotes around the value, and a
# trailing ` # comment` (a `#` with no space before it is part of the value).
ENV_FILE ?= $(REPO_TOP)/.env
HASH := \#
ifneq (,$(wildcard $(ENV_FILE)))
ENV_KEYS := $(shell sed -n 's/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}\([A-Za-z_][A-Za-z0-9_]*\)=.*/\2/p' $(ENV_FILE))
env_value = $(strip $(shell sed -n 's/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}$(1)=//p' $(ENV_FILE) | tail -1 \
	| sed -e 's/[[:space:]]\{1,\}$(HASH).*$$//' -e 's/[[:space:]]*$$//' \
	      -e 's/^"\(.*\)"$$/\1/' -e "s/^'\(.*\)'$$/\1/"))
# Escape any `#` left in a value so make doesn't read it as a comment.
$(foreach k,$(ENV_KEYS),$(eval $(k) := $(subst $(HASH),\$(HASH),$(call env_value,$(k)))))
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
