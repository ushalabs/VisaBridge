# VisaBridge

Immigration case and financial-readiness workspace for **US family-sponsored consular processing**, built first for
Pakistani F4 families at the National Visa Center stage.

> VisaBridge is independent software. It is not a government service, does not provide legal advice and cannot
> guarantee any outcome. Every calculation shows its source, effective date and arithmetic.

## Status

Development in progress on branch `claude/project-thread-vjzl83`. See [docs/PROGRESS.md](docs/PROGRESS.md) and
[docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md) for what is implemented and tested.
**No cloud infrastructure has been created.** Deployment is gated on explicit owner approval (see the master spec,
Gates B–E).

## Architecture

| Part | Tech | Path |
|---|---|---|
| Web | Next.js 16 (App Router), TypeScript, Tailwind 4 | `apps/web` |
| API + worker + scheduler | FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 | `services/api` |
| Policy datasets | Versioned JSON with source/effective dates | `policies/us` |
| E2E | Playwright | `tests/e2e` |
| Containers | Multi-stage, non-root images; Docker Compose | `docker-compose.yml` |
| Kubernetes | Helm chart, kind locally, K3s on EC2 later | `deploy/` |
| IaC | Terraform (validated only, never applied without approval) | `infra/terraform` |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DECISIONS.md](docs/DECISIONS.md).

## Run locally

Prerequisites: Docker Desktop (WSL2 backend on Windows), Git, Node 22+, Python 3.12+.

```bash
make setup        # or: .\scripts\vb.ps1 setup
make dev          # or: .\scripts\vb.ps1 dev
make seed-demo    # optional synthetic demo accounts (prints the generated password once)
```

| URL | What |
|---|---|
| http://localhost:3000 | Web app |
| http://localhost:8000/health/ready | API readiness (also `/health/live`, `/version`, `/metrics`) |
| http://localhost:8000/api/docs | OpenAPI (development only) |
| http://localhost:8025 | Mailpit — local mail capture for verification/reset emails |

Postgres is not published to the host. All published ports bind to `127.0.0.1`.

## Tests

```bash
make test         # API unit + integration tests on a real Postgres (test container on 127.0.0.1:55432) + web unit tests
make test-e2e     # Playwright against the running Compose stack
make lint
make verify       # all of the above
```

Windows: `.\scripts\vb.ps1 test`, etc. Common issue: if Docker Desktop is not running, Compose and the test database
fail with `dockerDesktopLinuxEngine ... cannot find the file` — start Docker Desktop and retry.

## Sources

Official sources and the date each dataset was verified are listed in [docs/POLICY_REGISTRY.md](docs/POLICY_REGISTRY.md).
