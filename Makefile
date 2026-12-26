PY ?= python

.PHONY: test test-slow test-real figures study app

test:
	$(PY) -m pytest -q -m "not slow and not real"
	$(PY) tools/check_tracked.py

test-slow:
	$(PY) -m pytest -q -m slow

test-real:
	$(PY) -m pytest -q -m real

# Stage 1: F1 and F2 from registry/splits (hash-checked). F3, F4, F11 join in stage 2 from registry/results/.
FIGURES ?= f1 f2
figures:
	PYTHONPATH=src $(PY) -m triage.figures.make $(FIGURES)

study:
	@test -n "$$TRIAGE_DATA_ROOT" || { echo "study: set TRIAGE_DATA_ROOT to the registered data root"; exit 2; }
	PYTHONPATH=src $(PY) -m triage.study.lock --repo "$(CURDIR)" --data-root "$$TRIAGE_DATA_ROOT"

app:
	@echo "app: not implemented until Task 21"; exit 1
