.PHONY: setup lint test check data cfnai-archive regimes construct backtest risk attribution quality ask mcp usage eval eval-score app

PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python)

setup:            ## Install the package and dev tools
	pip install -e ".[dev]"

lint:             ## Style and correctness checks
	$(PYTHON) -m ruff check .

test:             ## Run the test suite with coverage
	$(PYTHON) -m pytest --cov=plab --cov=agent --cov=mcp_server --cov=evals --cov-report=term-missing

check: lint test  ## Everything CI runs

data:             ## Step 1: download, validate and snapshot data (ARGS=--offline rebuilds)
	$(PYTHON) -m plab.data $(ARGS)

cfnai-archive:    ## Step 1: rebuild first-release CFNAI-MA3, 2007-2011 (needs .[archive])
	$(PYTHON) -m plab.cfnai_archive

regimes:          ## Step 2: label months and write the regime report
	$(PYTHON) -m plab.regimes $(ARGS)

construct:        ## Step 3: month-end target weights for every strategy
	$(PYTHON) -m plab.construct $(ARGS)

backtest:         ## Step 4: back-test every strategy with costs and financing
	$(PYTHON) -m plab.backtest $(ARGS)

risk:             ## Step 5: daily risk, VaR backtest, factors and stress replays
	$(PYTHON) -m plab.risk $(ARGS)

attribution:      ## Step 6: Brinson-Fachler against 60/40, Carino-linked
	$(PYTHON) -m plab.attribution $(ARGS)

quality:          ## Step 7: reconcile against a synthetic administrator with planted breaks
	$(PYTHON) -m plab.quality $(ARGS)

ask:              ## Step 8: ask the AI analyst (Q="question"); needs DEEPSEEK_API_KEY in .env
	$(PYTHON) -m agent.analyst "$(Q)"

mcp:              ## Step 8: serve the analyst's tools over MCP (stdio)
	$(PYTHON) -m mcp_server.server

eval:             ## Step 9: run the golden set live (needs the snapshot and DEEPSEEK_API_KEY)
	$(PYTHON) -m evals.run_evals $(ARGS)

eval-score:       ## Step 9: re-score the latest stored run without calling the model
	$(PYTHON) -m evals.run_evals --rescore

usage:            ## Flag irregular increases in the analyst's token use (exits 1 if any)
	$(PYTHON) -m agent.usage

app:              ## Step 10: run the web app locally
	@echo "Not built yet (Step 10)"
