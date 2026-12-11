# VisaBridge developer commands. Windows users without GNU make: use scripts/vb.ps1 (same target names).
SHELL := bash
API := services/api
WEB := apps/web
E2E := tests/e2e
PY := $(API)/.venv/bin/python
TESTDB_URL ?= postgresql+psycopg://vb:vbtest@127.0.0.1:55432/vb_test

.PHONY: setup dev migrate seed-demo lint test test-integration test-e2e k8s-test verify clean testdb down

setup:            ## verify prerequisites and install local deps (no cloud resources)
	@for t in git docker node npm python3; do command -v $$t >/dev/null || { echo "missing: $$t"; exit 1; }; done
	docker compose version
	python3 -m venv $(API)/.venv && $(PY) -m pip install -q -r $(API)/requirements-dev.txt
	cd $(WEB) && npm ci
	cd $(E2E) && npm ci && npx playwright install chromium

dev:              ## build and start the full stack
	docker compose up -d --build

down:
	docker compose down

migrate:
	docker compose run --rm migrate

seed-demo:        ## synthetic data only; guarded by VB_ALLOW_DEMO_SEED
	docker compose exec -T api python -m app.cli seed-demo

lint:
	cd $(API) && .venv/bin/ruff check app tests
	cd $(WEB) && npm run lint && npm run typecheck

testdb:
	docker start vb-testdb 2>/dev/null || docker run -d --name vb-testdb -e POSTGRES_USER=vb -e POSTGRES_PASSWORD=vbtest \
	  -e POSTGRES_DB=vb_test -p 127.0.0.1:55432:5432 postgres:16.16-alpine3.25
	@for i in $$(seq 1 30); do docker exec vb-testdb pg_isready -U vb >/dev/null 2>&1 && break; sleep 1; done

test: testdb      ## unit + API/DB integration tests (real Postgres) and frontend unit tests
	cd $(API) && VB_DATABASE_URL=$(TESTDB_URL) .venv/bin/python -m pytest --cov --cov-report=term --cov-report=xml
	cd $(WEB) && npm test

test-integration: test

test-e2e:         ## Playwright against the running Compose stack
	cd $(E2E) && npx playwright test

k8s-test:         ## kind cluster + Helm install + smoke (see deploy/scripts/kind-test.sh)
	bash deploy/scripts/kind-test.sh

verify: lint test test-e2e

clean:            ## non-destructive: stops containers, keeps volumes
	docker compose down
	@echo "Volumes kept. To delete local data: docker compose down -v (asks nothing; be sure)."
