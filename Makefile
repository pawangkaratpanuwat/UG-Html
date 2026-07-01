# GPSC Underground Cable System — local development helpers.
# Run `make` (or `make help`) to list targets. Quick start: `make install run`.

PYTHON ?= python3
VENV   := .venv
BIN    := $(CURDIR)/$(VENV)/bin
APP    := code/UG.py

.DEFAULT_GOAL := help

.PHONY: help install env run web seed test clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	  | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

$(VENV): ## Create the virtual environment
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip

install: $(VENV) ## Create .venv and install dependencies
	$(BIN)/pip install -r code/requirements.txt

env: ## Create code/.env from the template (won't overwrite an existing one)
	@if [ -f code/.env ]; then \
	  echo "code/.env already exists — leaving it untouched"; \
	else \
	  cp code/.env.example code/.env && echo "Created code/.env — edit your DB credentials"; \
	fi

run: ## Run the Streamlit app (works without a DB — uses demo data)
	$(BIN)/streamlit run $(APP)

web: install ## Run the HTML web app at http://localhost:8000
	$(BIN)/uvicorn code.api:app --reload --host 0.0.0.0 --port 8000

seed: ## Generate code/test_data.xlsx sample inspection data
	cd code && $(BIN)/python generate_test_data.py

test: ## Run all test suites
	cd code && $(BIN)/python -m pytest tests/ analysis/tests/ -v

clean: ## Remove the venv and Python caches
	rm -rf $(VENV)
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type d -name .pytest_cache -prune -exec rm -rf {} +
