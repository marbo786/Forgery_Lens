PYTHON ?= python
REPRODUCE_ARGS ?=

.PHONY: setup test lint demo reproduce

setup:
	$(PYTHON) scripts/setup.py

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check api research scripts tests web/frontend/scripts

web/frontend/node_modules/.package-lock.json: web/frontend/package-lock.json
	npm --prefix web/frontend ci

demo: web/frontend/node_modules/.package-lock.json
	npm --prefix web/frontend run demo

reproduce:
	$(PYTHON) scripts/reproduce.py $(REPRODUCE_ARGS)
