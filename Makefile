.PHONY: setup lint test check data backtest eval app

setup:            ## Install the package and dev tools
	pip install -e ".[dev]"

lint:             ## Style and correctness checks
	ruff check .

test:             ## Run the test suite with coverage
	pytest --cov=plab --cov-report=term-missing

check: lint test  ## Everything CI runs

data:             ## Step 1: download, validate and snapshot data
	@echo "Not built yet (Step 1)"

backtest:         ## Step 4: run all strategies
	@echo "Not built yet (Step 4)"

eval:             ## Step 9: run the AI evaluation suite
	@echo "Not built yet (Step 9)"

app:              ## Step 10: run the web app locally
	@echo "Not built yet (Step 10)"
