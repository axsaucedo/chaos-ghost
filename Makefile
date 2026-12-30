.DEFAULT_GOAL := help
.PHONY: help setup run look pictures film test holdout lint count clean install start serve tests

PROJECT ?= .
# The real program, looked up once: python3 can be a script that looks for its version at each start. Its folder is first in the PATH of
# the checks, since the small projects start python3 by its name.
PY := $(shell python3 -c 'import sys; print(sys.executable)')
CHECK = MAKEFLAGS= PATH="$(patsubst %/,%,$(dir $(PY))):$$PATH" $(PY)

install: setup
start serve: run
tests: test

help: ## list the targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup: ## check that the tools are here, nothing is installed
	@python3 -c 'import sys; sys.exit(sys.version_info < (3, 13) and "Python 3.13 or newer is needed")'
	@git --version >/dev/null && make --version >/dev/null && echo ready

run: ## plant faults: make run PROJECT=folder ARGS="--count 5"
	@python3 -m fault_planter $(PROJECT) $(ARGS)

look: ## draw a recorded real run, to see how it looks
	@python3 -m fault_planter.drawing

pictures: ## draw the pictures of WALKTHROUGH.md again, from real runs: ONLY="03 04"
	@sh docs/walkthrough/pictures.sh $(ONLY)

film: ## make the films in docs/ again, from real runs
	@python3 docs/walkthrough/film.py

test: ## run the checks and count their sources of truth
	@$(CHECK) -m tests

holdout: ## run the checks of the separate worker
	@$(CHECK) -m unittest discover -s holdout

lint: ## fail on anything borrowed that FORBIDDEN.md rules out
	@$(PY) tests/lint.py

clean: ## remove what runs leave behind: the demo, compiled Python and the built examples
	@rm -rf tmp/demo tmp/pictures examples/c/test_till examples/rust/target
	@find . -name __pycache__ -type d -prune -exec rm -rf {} +

COMMITS = git rev-list --count --no-merges --full-history HEAD --

count: ## count the commits that changed the product, its checks and the records
	@echo "product $$($(COMMITS) fault_planter)"
	@echo "checks $$($(COMMITS) tests holdout examples)"
	@echo "records $$($(COMMITS) '*.md' ':!fault_planter' ':!tests' ':!holdout' ':!examples')"
