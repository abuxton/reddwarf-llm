# Git / GitHub helpers.

.PHONY: gh
gh: ## Check that the GitHub CLI is installed
	@command -v gh >/dev/null 2>&1 || { echo "GitHub CLI (gh) is not installed: https://cli.github.com/"; exit 1; }
	@echo "GitHub CLI (gh) is installed."
