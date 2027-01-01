.DEFAULT_GOAL := help
.PHONY: help setup run look pictures film test test-all holdout lint count clean install start serve tests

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

# test-all is every check of tests/ and holdout/. The holdouts run in two halves beside make test, which takes two checks at a time by itself.
# With JOBS below 4 it is one after the other. Those that measure seconds come last and alone. What a part printed is in tmp/all/PART.log.
# A check that is skipped makes it red, and it says what is missing: Go, Rust, or the clones of pflag and toml in tmp/clones.
# Not in it: make look, make pictures and make film, which draw and judge nothing. tests/test_look.py checks make look.
JOBS ?= 4
TIMED := tests.test_budget.
TIMED_HOLDOUT := test_intent_07_budget_ends_the_run test_look_bars_fill_once_and_settle
PARTS := tests holdout-1 holdout-0 tests-timed holdout-timed
BESIDE := $(if $(filter 1 2 3,$(JOBS)),;,&)
NAMES = $(shell sed -n 's/^    def \(test_[a-z0-9_]*\).*/\1/p' $(1))
FILES = $(filter-out $(TIMED),$(patsubst tests/%.py,tests.%.,$(wildcard tests/test_*.py)))
HALF = $(shell printf '%s\n' $(filter-out $(TIMED_HOLDOUT),$(call NAMES,holdout/test_*.py)) | awk 'NR % 2 == $(1)')
HOLDOUT = unittest discover -s holdout $(addprefix -k ,$(1))
PART = { echo none > tmp/all/$(1).code; begun=$$(date +%s); $(CHECK) -m $(2) > tmp/all/$(1).log 2>&1; code=$$?; \
	  echo $$code > tmp/all/$(1).code; echo "$(1): exit code $$code, $$(($$(date +%s) - begun)) s"; }

test-all: ## every check there is, those of the holdout too, and how many passed: before a merge
	@for tool in git cc go cargo sandbox-exec; do command -v $$tool > /dev/null || { echo "make test-all needs $$tool, which is not on this machine"; exit 1; }; done
	@mkdir -p tmp/all
	@$(call PART,tests,tests $(FILES)) $(BESIDE) \
	  $(call PART,holdout-1,$(call HOLDOUT,$(call HALF,1))) $(BESIDE) \
	  $(call PART,holdout-0,$(call HOLDOUT,$(call HALF,0))); wait; \
	  $(call PART,tests-timed,tests $(TIMED)); \
	  $(call PART,holdout-timed,$(call HOLDOUT,$(TIMED_HOLDOUT)))
	@grep -hE -A6 '^(not ok |ok .*# SKIP|FAIL: |ERROR: )' $(PARTS:%=tmp/all/%.log) || true
	@cat $(PARTS:%=tmp/all/%.log) | awk -v all=$(words $(call NAMES,tests/test_*.py holdout/test_*.py)) -v codes="$$(cat $(PARTS:%=tmp/all/%.code) | tr '\n' ' ')" ' \
	  /^[0-9]+ checks: / { ok += $$3; red += $$5 } \
	  /^Ran [0-9]+ tests? in / { ok += $$2 } \
	  /^(OK|FAILED) \(/ { gsub(/[(),=]/, " "); for (i = 2; i < NF; i += 2) { ok -= $$(i + 1); if ($$i != "skipped") red += $$(i + 1) } } \
	  END { none = all - ok - red; printf "test-all: %d of %d checks passed, %d failed, %d did not run\n", ok, all, red, none; exit codes != "0 0 0 0 0 " || none != 0 || !all }'

lint: ## fail on anything borrowed that FORBIDDEN.md rules out
	@$(PY) tests/lint.py
	@ruff check --quiet --isolated --no-cache --select F,E9 fault_planter tests

clean: ## remove what runs leave behind: the demo, compiled Python and the built examples
	@rm -rf tmp/demo tmp/pictures examples/c/test_till examples/rust/target
	@find . -name __pycache__ -type d -prune -exec rm -rf {} +

COMMITS = git rev-list --count --no-merges --full-history HEAD --

count: ## count the commits that changed the product, its checks and the records
	@echo "product $$($(COMMITS) fault_planter)"
	@echo "checks $$($(COMMITS) tests holdout examples)"
	@echo "records $$($(COMMITS) '*.md' ':!fault_planter' ':!tests' ':!holdout' ':!examples')"
