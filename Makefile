.PHONY: setup check test content-check lint dev-api dev-web up model-download model-deploy model-warm model-smoke

setup:            ## install API (venv) and web dependencies
	cd api && uv venv -q && uv pip install -e ".[dev]"
	cd web && npm ci

content-check:    ## validate every file in content/ (schemas, cross-references, type separation)
	cd api && .venv/bin/manas-content

test:             ## API test suite
	cd api && .venv/bin/pytest -q

lint:
	cd api && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/mypy src
	cd web && npm run lint && npx tsc --noEmit

check: content-check lint test   ## everything CI runs

dev-api:          ## API on :8000 (reloads on code changes)
	cd api && MANAS_API_DOCS=true .venv/bin/uvicorn manas_ai.app:app --reload --port 8000

dev-web:          ## web on :3000, proxying /api to :8000
	cd web && npm run dev

up:               ## full stack in Docker (Postgres + API + web)
	docker compose up --build

model-download:   ## one-off: fetch AyurParam weights into the Modal volume (needs `modal setup` + secret)
	cd api && uv pip install -q -e ".[deploy]" && .venv/bin/modal run ../deploy/modal/ayurparam_server.py::download

model-deploy:     ## deploy the AyurParam GPU endpoint on Modal
	cd api && .venv/bin/modal deploy ../deploy/modal/ayurparam_server.py

model-warm:       ## start the AyurParam GPU ahead of a demo (reads MANAS_LLM_BASE_URL and _API_KEY from api/.env)
	@cd api && set -a && . ./.env && set +a && curl -fsS -X POST -H "Authorization: Bearer $$MANAS_LLM_API_KEY" "$${MANAS_LLM_BASE_URL%/v1}/v1/warm" && echo

model-smoke:      ## run the app's real prompts against the live model (needs MANAS_LLM_* in the environment)
	cd api && MANAS_LLM_PROVIDER=openai .venv/bin/python scripts/smoke_llm.py
