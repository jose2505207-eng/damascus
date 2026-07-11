# Damascus — developer entrypoints.
# Everything works offline with MOCK_MODEL=1; real mode needs a vLLM endpoint.

PY ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
N ?= 3

.PHONY: setup mock-loop loop dashboard results check-tasks test mcp clean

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

## dashboard: build the static forge dashboard from runs/ (open dashboard/index.html)
dashboard:
	$(PY) -m damascus.dashboard_build --runs runs --template dashboard/template.html --out dashboard/index.html
	@echo "Open dashboard/index.html in a browser (works from file://)."

## mcp: start the MCP server on stdio (for Claude Code / Claude Desktop)
mcp:
	$(PY) -m damascus_mcp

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
