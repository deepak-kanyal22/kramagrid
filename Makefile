.PHONY: backend-install backend frontend-install frontend build test seed clean

backend-install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

frontend-install:
	cd frontend && npm install

frontend:
	cd frontend && npm run dev

build:
	cd frontend && npm run build

test:
	cd backend && .venv/bin/pytest -q

seed:
	cd backend && .venv/bin/python scripts/generate_seed.py

clean:
	rm -rf backend/.venv frontend/node_modules frontend/dist backend/data/schedules.db
