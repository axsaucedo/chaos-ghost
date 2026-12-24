.DEFAULT_GOAL := help
.PHONY: help setup run test

PROJECT ?= .

help: ## list the targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup: ## check that the tools are here, nothing is installed
	@python3 -c 'import sys; sys.exit(sys.version_info < (3, 13) and "Python 3.13 or newer is needed")'
	@git --version >/dev/null && make --version >/dev/null && echo ready

run: ## plant faults: make run PROJECT=folder ARGS="--count 5"
	@python3 -m fault_planter $(PROJECT) $(ARGS)

test: ## run the checks and count their sources of truth
	@python3 -m tests
