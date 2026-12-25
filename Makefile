.DEFAULT_GOAL := help
.PHONY: help setup run look test holdout lint count

PROJECT ?= .

help: ## list the targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup: ## check that the tools are here, nothing is installed
	@python3 -c 'import sys; sys.exit(sys.version_info < (3, 13) and "Python 3.13 or newer is needed")'
	@git --version >/dev/null && make --version >/dev/null && echo ready

run: ## plant faults: make run PROJECT=folder ARGS="--count 5"
	@python3 -m fault_planter $(PROJECT) $(ARGS)

look: ## draw a recorded real run, to see how it looks
	@python3 -m fault_planter.drawing

test: ## run the checks and count their sources of truth
	@python3 -m tests

holdout: ## run the checks of the separate worker
	@python3 -m unittest discover -s holdout

lint: ## fail on anything borrowed that FORBIDDEN.md rules out
	@python3 tests/lint.py

COMMITS = git rev-list --count --no-merges --full-history HEAD --

count: ## count the commits that changed the product, its checks and the records
	@echo "product $$($(COMMITS) fault_planter)"
	@echo "checks $$($(COMMITS) tests holdout examples)"
	@echo "records $$($(COMMITS) '*.md' ':!fault_planter' ':!tests' ':!holdout' ':!examples')"
