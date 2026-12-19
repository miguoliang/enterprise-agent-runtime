.PHONY: install test lint demo eval api

install:
	python3 -m pip install -e ".[dev]"

test:
	python3 -m pytest -q

lint:
	python3 -m ruff check src tests scripts
	python3 -m ruff format --check src tests scripts

fmt:
	python3 -m ruff format src tests scripts
	python3 -m ruff check --fix src tests scripts

demo:
	python3 scripts/run_demo.py

eval:
	python3 scripts/run_eval.py --out reports

api:
	python3 -m uvicorn enterprise_agent_runtime.app:app --host 0.0.0.0 --port 8000
