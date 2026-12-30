# The checks on GitHub call these same commands.

PYTHON ?= python

.PHONY: help check lint types test offline faults format

help: ## Show this list
	@awk -F ':.*## ' '/^[a-z]+:.*## / { printf "make %-9s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

check: lint types test ## What every change has to pass

lint: ## Style and likely mistakes
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

types: ## Type check, strict
	$(PYTHON) -m mypy

test: ## All tests, with coverage
	$(PYTHON) -m pytest --cov

offline: ## All tests again, while the system cuts off the network
	tools/without_network.sh $(PYTHON) -m pytest --cov

faults: ## Plant every fault and see which test notices it (takes minutes)
	$(PYTHON) tools/planted_faults.py

format: ## Repair the style
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m ruff format .
