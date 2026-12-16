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
| CI | GitHub Actions: lint, test, build, Trivy scan, publish to GHCR | `.github/workflows/cicd.yml` |
| Kubernetes | Kustomize base + local kind overlay | `k8s/` |

Continuous deployment and monitoring are not implemented yet.

Details: [docs/DECISIONS.md](docs/DECISIONS.md).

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

## Kubernetes (local kind cluster)

`k8s/base` holds the manifests (namespace, ConfigMaps, Postgres StatefulSet, migration Job, API / web / worker /
scheduler Deployments, Services, Ingress). `k8s/overlays/kind` adds what a laptop cluster lacks: an in-cluster NFS server
so the shared document volume can be `ReadWriteMany`. No cloud resources are created.

Design notes:

- **Images** are `ghcr.io/ushalabs/visabridge-api` and `-web` (tag `latest` by default; pin the CI short SHA with
  `images:` in `k8s/base/kustomization.yaml`). Pods reference an optional `ghcr-pull` pull secret, so private packages
  work once you create it (below); public ones need nothing.
- **Secrets** are never in git. `k8s/base/secret.example.yaml` is a placeholder file that is not part of the kustomization.
- **Document storage** is shared by the API and worker pods through one `ReadWriteMany` PVC. On a real cluster set
  `storageClassName` in `k8s/base/documents-pvc.yaml` to an RWX class (EFS, Filestore, Azure Files, NFS, CephFS).
  A `ReadWriteOnce` volume is *not* enough once pods run on more than one node.
- **API** runs one uvicorn process per pod (`--workers 1`) because metrics are kept in memory; scale with replicas.
- **Scheduler** is a single replica with `Recreate` (it also holds a Postgres advisory lock). Workers can scale freely.
- **Migrations** run as a Job; API, worker and scheduler pods wait (init container) until the schema is at Alembic head.
- Only the web tier is exposed by the Ingress; it proxies `/api/*` to the ClusterIP-only API.

Prerequisites: Docker Desktop, [kind](https://kind.sigs.k8s.io/) 0.33+, kubectl. Run from the repo root (PowerShell):

```powershell
kind create cluster --name visabridge --config k8s/overlays/kind/kind-config.yaml
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.14.5/deploy/static/provider/kind/deploy.yaml
kubectl -n ingress-nginx wait --for=condition=ready pod -l app.kubernetes.io/component=controller --timeout=240s
kubectl create namespace visabridge
```

Create the secret from random values (nothing is written to disk):

```powershell
$rand = { -join ((1..24) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) }) }
$fernet = [Convert]::ToBase64String([byte[]](1..32 | ForEach-Object { Get-Random -Maximum 256 })).Replace('+','-').Replace('/','_')
kubectl -n visabridge create secret generic visabridge-secrets --from-literal=db-password=$(& $rand) --from-literal=field-encryption-key=$fernet --from-literal=billing-webhook-secret=$(& $rand)
```

If the GHCR packages are private, also create a pull secret with a token that has `read:packages`:

```powershell
kubectl -n visabridge create secret docker-registry ghcr-pull --docker-server=ghcr.io --docker-username=<github-user> --docker-password=<token>
```

Deploy and check:

```powershell
kubectl apply -k k8s/overlays/kind
kubectl -n visabridge get pods -w
```

Open http://visabridge.localhost:8080 (the `.localhost` name resolves to 127.0.0.1). Optional synthetic demo accounts
(the generated password is printed once in the log):

```powershell
kubectl apply -f k8s/demo/seed-demo-job.yaml
kubectl -n visabridge logs job/visabridge-seed-demo
```

Re-deploying after changing the image tag: Jobs are immutable, so delete the migration Job first.

```powershell
kubectl -n visabridge delete job visabridge-migrate --ignore-not-found
kubectl apply -k k8s/overlays/kind
```

Tear down: `kind delete cluster --name visabridge`.

Notes: the stack runs with `VB_ENV=staging` over plain HTTP (`VB_COOKIE_SECURE=false`); behind TLS set it to `true`.
`VB_TRUSTED_PROXIES` in `k8s/base/configmap.yaml` must match your cluster's pod CIDR (kind default `10.244.0.0/16`).
There is no mail server in the stack, so e-mails are not delivered unless you set `VB_SMTP_HOST`; the seeded demo
accounts are already verified.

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
