# Contributing to KramaGrid

Thanks for considering a contribution! KramaGrid is a Smart India Hackathon project; issues and
pull requests are welcome.

## Development setup

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install
```

Run the backend on `:8000` (`uvicorn app.main:app --reload`) and the frontend dev server on `:5173`
(`npm run dev`; API calls are proxied).

## Tests

```bash
cd backend && pytest -q          # full backend suite
cd frontend && npm run build     # type-check + production build
```

Please add a test for every bug fix or new feature:

- solver / heuristic / verifier logic → unit tests in `backend/tests/`
- API behaviour → integration tests with `TestClient`
- a planted violation in the verifier → adversarial test in `test_verifier.py`

## Code style

- Python: type hints, small pure functions, docstrings on modules and public functions.
- TypeScript: strict mode, typed API client in `src/api.ts` — no `any` unless unavoidable.
- Keep the architecture honest: the solver proposes, `verifier.py` disposes. Never skip the
  independent verification step.

## Workflow

- Commit style: conventional commits — `feat(solver): …`, `fix(api): …`, `test(verifier): …`,
  `docs(readme): …`.
- Before opening a PR: tests green, `npm run build` passes, no secrets or database files added.
- Seed data changes: edit `backend/scripts/generate_seed.py` and regenerate
  `backend/data/seed_college.json`.
