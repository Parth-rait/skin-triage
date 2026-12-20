PY ?= python

.PHONY: test test-slow test-real figures study app

test:
	$(PY) -m pytest -q -m "not slow and not real"
	$(PY) tools/check_tracked.py

test-slow:
	$(PY) -m pytest -q -m slow

test-real:
	$(PY) -m pytest -q -m real

figures:
	@echo "figures: not implemented until Task 14"; exit 1

study:
	@echo "study: not implemented until Task 15 (registration tag check)"; exit 1

app:
	@echo "app: not implemented until Task 21"; exit 1
