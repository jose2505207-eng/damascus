# Damascus — developer entrypoints.
# Everything works offline with MOCK_MODEL=1; real mode needs a vLLM endpoint.

PY ?= python3            # bootstrap interpreter — only used to CREATE the venv
VENV ?= .venv
BIN := $(VENV)/bin
RUN := $(BIN)/python     # in-venv interpreter — used to RUN everything (has deps)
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
	MOCK_MODEL=1 PYTHON=$(RUN) ./loop.sh $(N)

## loop: run N cycles against the real vLLM endpoint ($BASE_URL / $MODEL)
loop:
	PYTHON=$(RUN) ./loop.sh $(N)

## dashboard: build the static forge dashboard from runs/ (open dashboard/index.html)
dashboard:
	$(RUN) -m damascus.dashboard_build --runs runs --template dashboard/template.html --out dashboard/index.html
	@echo "Open dashboard/index.html in a browser (works from file://)."

## mcp: start the MCP server on stdio (for Claude Code / Claude Desktop)
mcp:
	$(RUN) -m damascus_mcp

## results: regenerate the README results table from runs/ artifacts
results:
	$(RUN) -m damascus.results --runs runs/ --write-readme

## check-tasks: assert every task fails on its stub and passes on mock/golden.py
check-tasks:
	$(RUN) -m damascus.runner --check-tasks --tasks tasks/

## test: unit tests for the harness (schema/runner/improver/gate)
test:
	$(RUN) -m pytest tests -q

clean:
	rm -rf $(VENV) **/__pycache__ .pytest_cache
