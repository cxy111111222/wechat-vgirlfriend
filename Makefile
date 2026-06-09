.PHONY: dev api worker web install lint

install:
	pip install -r requirements.txt -r requirements-dev.txt
	cd web && npm install

test:
	python -m pytest tests/ -q

dev: redis
	uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

redis:
	docker compose up -d redis

worker:
	python -m worker.consumer

web:
	cd web && npm run dev

lint:
	ruff check api orchestrator worker
