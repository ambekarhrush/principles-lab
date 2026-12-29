.PHONY: news dashboard desk-web demo demo-pack demo-page demo-api demo-web rag-index rag-eval setup lint test check data cfnai-archive regimes construct backtest risk attribution quality ask mcp mcp-live usage eval eval-score export live api app brief pdf web-test

PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python)

setup:            ## Install the package, dev tools and the web app's packages
	pip install -e ".[dev,app,rag]"
	cd web && npm ci

lint:             ## Style and correctness checks
	$(PYTHON) -m ruff check .

test:             ## Run the test suite with coverage
	$(PYTHON) -m pytest --cov=plab --cov=agent --cov=mcp_server --cov=evals --cov=api --cov-report=term-missing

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

rag-index:        ## Step 12: index the method documents for search_docs, then re-score retrieval.
	$(PYTHON) -m plab.retrieval         # rerun after any edit to PRINCIPLES, METHODOLOGY or DATA:
	$(PYTHON) -m evals.retrieval        # a stale index is refused, and its test fails

rag-eval:         ## Step 12: retrieval recall and MRR for keyword, meaning and fused ranking
	$(PYTHON) -m evals.retrieval

mcp:              ## Step 8: serve the analyst's tools over MCP (stdio)
	$(PYTHON) -m mcp_server.server

mcp-live:         ## Step D5: serve the live portfolio's tools over MCP (run `make dashboard` first)
	$(PYTHON) -m mcp_server.live

eval:             ## Step 9: run the golden set live (needs the snapshot and DEEPSEEK_API_KEY)
	$(PYTHON) -m evals.run_evals $(ARGS)

eval-score:       ## Step 9: re-score the latest stored run without calling the model
	$(PYTHON) -m evals.run_evals --rescore

usage:            ## Flag irregular increases in the analyst's token use (exits 1 if any)
	$(PYTHON) -m agent.usage

export:           ## Step 10: write the pages' data from the committed reports (web/public/data)
	$(PYTHON) -m plab.export $(ARGS)

live:             ## Step D1: refresh live market data and value the portfolio (needs both data keys)
	$(PYTHON) -m plab.holdings --refresh

news:             ## Step D4: fetch and read a day of headlines (needs DEEPSEEK_API_KEY)
	$(PYTHON) -m agent.collect

dashboard:        ## Step D2: the live portfolio on http://localhost:3000/live (run `make live` first)
	$(MAKE) -j2 api desk-web

demo-pack:        ## Step D7: save prices, headlines, the page and the agent's answers (needs the key)
	cd web && npm run build
	$(PYTHON) -m agent.pack build

demo-page:        ## Step D7: put the page as it is now into the pack; asks nothing again
	cd web && npm run build
	$(PYTHON) -m agent.pack page

demo:             ## Step D7: check the pack, then run the dashboard from it; works without a connection
	$(PYTHON) -m agent.pack check
	$(MAKE) -j2 demo-api demo-web

demo-api:
	$(PYTHON) -m uvicorn --factory api.demo:create --port 8000

demo-web:
	$(PYTHON) -m http.server 3000 --bind 127.0.0.1 --directory data/live/pack/site

desk-web:
	cd web && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev

api:              ## Step 10: serve the Ask endpoint on :8000 (needs DEEPSEEK_API_KEY in .env)
	$(PYTHON) -m uvicorn api.main:app --port 8000

app: export       ## Step 10: export, then run the web app on :3000 (start `make api` for live Ask)
	cd web && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev

brief:            ## Step 11: refresh data, rerun the engines and write the morning brief (needs keys)
	$(PYTHON) -m agent.brief

pdf: export      ## Step 12: build the site; print the research note (4-5 pages) the engineering note (4) and the summary (3-4), with the README's figures
	cd web && npm run build && npm run pdf && npm run pdf -- --note engineering && npm run pdf -- --note summary --figures ../docs/images

web-test:         ## Step 10: web unit tests, production build and browser checks
	cd web && npm test && npm run build && npx playwright test
