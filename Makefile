PYTHON ?= python
REPRODUCE_ARGS ?=

.PHONY: setup test test-api lint demo reproduce

setup:
	$(PYTHON) scripts/setup.py

test:
	$(PYTHON) -m pytest

# API tests only; needs just api/requirements-dev.txt (no torch, OpenCV or scikit-learn).
test-api:
	$(PYTHON) -m pytest tests/test_api.py tests/test_imaging.py tests/test_signal.py tests/test_analysis_admission.py

lint:
	$(PYTHON) -m ruff check api research scripts tests web/frontend/scripts

web/frontend/node_modules/.package-lock.json: web/frontend/package-lock.json
	npm --prefix web/frontend ci

demo: web/frontend/node_modules/.package-lock.json
	npm --prefix web/frontend run demo

reproduce:
	$(PYTHON) scripts/reproduce.py $(REPRODUCE_ARGS)
