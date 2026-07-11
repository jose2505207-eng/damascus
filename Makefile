# Damascus — developer entrypoints.
# Everything works offline with MOCK_MODEL=1; real mode needs a vLLM endpoint.

PY ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
N ?= 3

.PHONY: setup mock-loop loop dashboard results check-tasks test clean

## setup: create a virtualenv and install dependencies
setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -r requirements.txt
	@echo "Done. Activate with: source $(VENV)/bin/activate"

## mock-loop: run N cycles fully offline (no network, no GPU)
mock-loop:
	MOCK_MODEL=1 ./loop.sh $(N)

## loop: run N cycles against the real vLLM endpoint ($BASE_URL / $MODEL)
loop:
	./loop.sh $(N)

## dashboard: launch the Streamlit dashboard over runs/
dashboard:
	streamlit run dashboard/app.py

## results: regenerate the README results table from runs/ artifacts
results:
	$(PY) -m damascus.results --runs runs/ --write-readme

## check-tasks: assert every task fails on its stub and passes on mock/golden.py
check-tasks:
	$(PY) -m damascus.runner --check-tasks --tasks tasks/

## test: unit tests for the harness (schema/runner/improver/gate)
test:
	$(PY) -m pytest tests -q

clean:
	rm -rf $(VENV) **/__pycache__ .pytest_cache
