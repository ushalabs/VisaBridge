# VisaBridge

Immigration case and financial-readiness workspace for **US family-sponsored consular processing**, built first for
Pakistani F4 families at the National Visa Center stage.

> VisaBridge is independent software. It is not a government service, does not provide legal advice and cannot
> guarantee any outcome. Every calculation shows its source, effective date and arithmetic. All demo data is synthetic.

| | |
|---|---|
| Live app | https://visabridge-z3wfj.centralindia.cloudapp.azure.com |
| Monitoring (read-only dashboard) | https://visabridge-z3wfj.centralindia.cloudapp.azure.com/grafana |
| API reference | [docs/api/README.md](docs/api/README.md) · [openapi.json](docs/api/openapi.json) |
| Architecture diagram | [docs/architecture/architecture.png](docs/architecture/architecture.png) (source: [architecture.mmd](docs/architecture/architecture.mmd)) |

## Contents

1. [Architecture](#architecture)
2. [Repository layout](#repository-layout)
3. [Setup](#setup)
4. [API documentation](#api-documentation)
5. [CI/CD pipeline](#cicd-pipeline)
6. [Hosting on Azure and continuous deployment](#hosting-on-azure-and-continuous-deployment)
7. [Monitoring](#monitoring)
8. [Tests](#tests)
9. [Team contributions](#team-contributions)
10. [Sources](#sources)

## Architecture

![VisaBridge architecture: GitHub, CI/CD, GHCR, K3s on Azure, monitoring](docs/architecture/architecture.png)

The diagram is generated from [docs/architecture/architecture.mmd](docs/architecture/architecture.mmd) (Mermaid);
re-render the PNG (3x scale) and SVG with `powershell -File docs/architecture/render.ps1` (needs Docker).

**Delivery path.** A pull request runs the `api`, `web` and `images` jobs. On `main`, the `images` job pushes
`ghcr.io/ushalabs/visabridge-api` and `-web` tagged with the 7-character commit SHA (and `latest`) to GHCR, and the
`deploy` job ships that SHA to the K3s VM on Azure.

**Runtime components**

| Component | Tech | Runs as | Notes |
|---|---|---|---|
| Web | Next.js 16, React 19, TypeScript, Tailwind 4 (`apps/web`) | Deployment ×2 | The only public app tier. Serves the UI and proxies `/api/*` to the API, so the API is never exposed. |
| API | FastAPI, SQLAlchemy 2, Pydantic (`services/api`) | Deployment ×2 | One uvicorn process per pod because request metrics live in process memory; scale with replicas. JSON logs, one line per request. |
| Worker | same image, `python -m app.worker worker` | Deployment ×2 | Durable job queue in Postgres (`SELECT … FOR UPDATE SKIP LOCKED`), e.g. PDF extraction, e-mail, notifications. |
| Scheduler | same image, `python -m app.worker scheduler` | Deployment ×1, `Recreate` | Enqueues periodic jobs; also guarded by a Postgres advisory lock. |
| Migrations | Alembic + policy dataset import | Job per deploy | API, worker and scheduler wait in an init container until the schema is at Alembic head. |
| Database | PostgreSQL 16 | StatefulSet + PVC | Never exposed outside the cluster. |
| Documents | filesystem volume | PVC shared by API and worker | `ReadWriteMany` in the base manifests; `ReadWriteOnce` on the single-node K3s VM (all pods share one node). |
| Policy datasets | versioned JSON with source and effective dates (`policies/us`) | baked into the API image | Imported by the migration Job. |
| Ingress / TLS | Traefik (K3s) + cert-manager + Let's Encrypt | kube-system / cert-manager | HTTP → HTTPS redirect; `Secure` cookies. |
| Monitoring | Prometheus, Grafana, Loki, Promtail, node-exporter (`monitoring/`) | namespace `monitoring` | Only Grafana is public; see [Monitoring](#monitoring). |

**Security choices.** Non-root, read-only-root-filesystem containers with all capabilities dropped; the app namespace
enforces Pod Security `restricted`; secrets are generated on the VM and never stored in git or GitHub; the VM's NSG
allows only 22, 80 and 443 and SSH is key-only; the CI deploy key can only run a fixed deploy script with a
namespace-scoped identity. More background: [docs/DECISIONS.md](docs/DECISIONS.md), [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Repository layout

| Path | What |
|---|---|
| `apps/web` | Next.js web app and its Dockerfile |
| `services/api` | FastAPI API, worker, scheduler, Alembic migrations, tests, Dockerfile |
| `policies/us` | Versioned policy datasets (JSON) |
| `fixtures/synthetic` | Synthetic PDFs for tests and demos |
| `tests/e2e` | Playwright end-to-end tests |
| `docker-compose.yml` | Local full stack |
| `k8s/base`, `k8s/overlays/{kind,azure}`, `k8s/demo` | Kubernetes manifests (Kustomize) |
| `monitoring/` | Prometheus, Grafana, Loki, Promtail manifests, dashboard JSON, alert test |
| `.github/workflows/cicd.yml` | CI/CD pipeline |
| `docs/` | Architecture diagram, API reference, decisions, threat model, progress |
| `scripts/` | Windows helper (`vb.ps1`), API docs generator |

## Setup

Prerequisites: Git and Docker Desktop (WSL2 backend on Windows). For running tests outside Docker also Node 24 and
Python 3.13.

### Option A: Docker Compose (quickest)

```bash
git clone https://github.com/ushalabs/VisaBridge.git
cd VisaBridge
docker compose up --build        # or: make dev / .\scripts\vb.ps1 dev   (adds -d)
```

Optional overrides go in a `.env` file copied from [.env.example](.env.example) (never commit `.env`). Compose builds both
images, starts Postgres, runs the migration and policy import (`migrate` exits with code 0), then starts the API, worker,
scheduler, web app and Mailpit.

| URL | What |
|---|---|
| http://localhost:3000 | Web app |
| http://localhost:8000/health/ready | API readiness (also `/health/live`, `/version`, `/metrics`) |
| http://localhost:8000/api/docs | Interactive OpenAPI docs (development only) |
| http://localhost:8025 | Mailpit, captures verification and password-reset e-mails |

Synthetic demo accounts (the generated password is printed once):

```bash
docker compose exec -T api python -m app.cli seed-demo      # or: make seed-demo
```

Stop with `docker compose down` (keeps data) or `docker compose down -v` (deletes the local database and documents).
Postgres is not published to the host and every published port binds to `127.0.0.1`.

### Option B: run the API and web tests natively

See [Tests](#tests). The API tests need the throw-away Postgres container that `make testdb` starts on `127.0.0.1:55432`.

### Option C: local Kubernetes (kind)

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

## API documentation

The full reference is generated from the code: **[docs/api/README.md](docs/api/README.md)** (every operation, grouped by
area) and **[docs/api/openapi.json](docs/api/openapi.json)** (import into Postman, Insomnia or any OpenAPI tool).
Regenerate after API changes:

```bash
cd services/api && python ../../scripts/gen_api_docs.py
```

Essentials:

- Base path `/api`; the browser always goes through the web tier, which proxies `/api/*` to the API.
- Sign in with `POST /api/auth/login` (`{"email", "password"}`); the session is the HttpOnly `vb_session` cookie.
- CSRF double submit: call `GET /api/auth/csrf`, then send the `vb_csrf` cookie value as header `x-csrf-token` on every
  POST, PUT, PATCH and DELETE.
- Errors are `{"error": {"code", "message", "details"}}` with a matching HTTP status; every response has `x-request-id`.
- Main areas: auth and account, cases and members, family (applicants), finance (sponsor households, I-864 checks), documents
  (upload, extraction, grants), forms, DS-260, civil documents, CSPA, visa bulletin and forecast, status, guidance,
  interview preparation, notifications, admin.
- Ops endpoints on the API port only: `/health/live`, `/health/ready` (checks the database and schema), `/version`, `/metrics`
  (Prometheus format).

## CI/CD pipeline

`.github/workflows/cicd.yml`, on every pull request and push to `main`:

| Job | What | When |
|---|---|---|
| `api` | ruff, pytest with coverage against a real Postgres service | always |
| `web` | ESLint, TypeScript check, Vitest, production build | always |
| `images` | build both images with Buildx, Trivy scan (fails on fixable CRITICAL), push `:<sha>` and `:latest` to GHCR | after `api` + `web`; push only on `main` |
| `deploy` | ship the SHA to the VM, run migrations, wait for a zero-downtime rollout, HTTPS smoke test | `main` only, after `images` |

Speed: Docker layers are cached in the GitHub Actions cache (`cache-from`/`cache-to: type=gha`, one scope per image), and
pip and npm downloads are cached by `setup-python` and `setup-node`, so a code-only change rebuilds only the last layers.
All base, service and BuildKit images are pulled from `mirror.gcr.io` to avoid Docker Hub rate limits. Actions are pinned
to commit SHAs.

## Hosting on Azure and continuous deployment

One Ubuntu 24.04 VM (`Standard_B2s_v2`, 2 vCPU / 8 GB; `Standard_B2ms` had no capacity in any allowed region) in
Central India runs K3s with Traefik, cert-manager and the `k8s/overlays/azure` overlay. Live at
https://visabridge-z3wfj.centralindia.cloudapp.azure.com (Azure DNS label + free Let's Encrypt certificate,
`VB_COOKIE_SECURE=true`). Demo data is synthetic only.

Azure resources, all in resource group `rg-visabridge` (about $72/month in total; deallocating the VM drops it to about $7):
VM `vm-visabridge`, 32 GiB Standard SSD OS disk, static Standard public IP with the DNS label, VNet, NIC and an NSG that
allows only TCP 22, 80 and 443. SSH is key-only (`PasswordAuthentication no`, `PermitRootLogin no`).

The overlay differs from the kind one: Traefik instead of ingress-nginx, `ReadWriteOnce` `local-path` storage for the
shared documents volume (one node, so every pod sees the same volume; go back to an RWX class if you add nodes),
HTTP to HTTPS redirect, and the public URL, secure cookies and K3s pod CIDR in the ConfigMap.

### One-time VM setup (already done for the live VM)

Run as the VM admin user (key `$HOME\.ssh\visabridge_azure`), from the repo root. First create the CI key pair, then upload `k8s/`
and run the admin bootstrap with its public half:

```powershell
ssh-keygen -t ed25519 -N '""' -C visabridge-ci-deploy -f $HOME\.ssh\visabridge_deploy
tar czf - k8s | ssh -i $HOME\.ssh\visabridge_azure azureuser@<fqdn> "rm -rf ~/stage && mkdir ~/stage && tar xzf - -C ~/stage"
ssh -i $HOME\.ssh\visabridge_azure azureuser@<fqdn> "DEPLOY_PUBKEY='$(Get-Content $HOME\.ssh\visabridge_deploy.pub)' bash ~/stage/k8s/overlays/azure/admin/bootstrap.sh"
```

`admin/bootstrap.sh` installs cert-manager and the Let's Encrypt issuer, creates the namespace (with its Pod Security
label `restricted`) and the application Secret from random values generated on the VM (never in git or GitHub), and sets
up the restricted CI deploy identity described below. Re-run it to update `vb-deploy`; changes to `admin/` are never
applied by CD.

### What the CI key can and cannot do

The CI key logs in as the no-sudo user `vbdeploy` and is bound by `restrict,command="/usr/local/bin/vb-deploy"`. There is
no shell, no port forwarding and no other command.

- `/usr/local/bin/vb-deploy` is a **fixed, root-owned** script (from `admin/vb-deploy`). The key cannot change it.
- Its only input is `deploy <commit-sha>` (hex, 7-40 characters) plus a `k8s/` archive on stdin. The archive is size-capped,
  must contain only regular files and directories under `k8s/`, and is **treated as data**: nothing in it is ever executed
  (a modified `deploy.sh`, `vb-deploy` or `bootstrap.sh` inside the archive is just a file that is ignored).
- The image tag is pinned by a wrapper kustomization written by the fixed script, not by editing uploaded files.
- Manifests are applied with a kubeconfig for the `vb-deployer` ServiceAccount (`admin/deployer-rbac.yaml`), which can manage
  the app's Deployments, StatefulSets, Jobs, Services, ConfigMaps, PVCs, Ingresses, PDBs and Traefik Middlewares **in the
  `visabridge` namespace only**. It cannot read Secrets, create pods directly, touch RBAC, the namespace or anything
  cluster-wide, and the namespace's `restricted` Pod Security level rejects privileged or host-level pods.
- Uploaded manifests can still change the application itself, which is what a deployment is. Protect `main` accordingly.

Tested on the live VM: arbitrary commands, a non-hex tag, shell injection in the tag, a symlink archive, a path-traversal
archive and an archive with files outside `k8s/` are all refused; an archive containing tampered scripts deploys normally
and none of them runs; `kubectl auth can-i` is `no` for secrets, namespaces, RBAC and nodes; and a privileged
Deployment is blocked by Pod Security.

### Continuous deployment

The `deploy` job in `.github/workflows/cicd.yml` runs on pushes to `main` after the `images` job has scanned and pushed
both images. It sends `k8s/` to the VM over SSH as `vbdeploy`; the fixed `vb-deploy` pins the image tag to the 7-character
commit SHA, deletes and re-runs the migration Job, waits for it, then waits for every Deployment rollout
(`maxUnavailable: 0`, so the old pods serve until the new ones are Ready). The job ends with an HTTPS smoke test.
Migrations run while the previous release is still serving, so keep them backward compatible (add first, remove in a later release).

### GitHub secrets to add (Settings > Secrets and variables > Actions)

| Secret | Value | How to create it |
|---|---|---|
| `DEPLOY_SSH_KEY` | private half of the CI deploy key (user `vbdeploy`) | `gh secret set DEPLOY_SSH_KEY < $HOME\.ssh\visabridge_deploy` (PowerShell: `Get-Content -Raw $HOME\.ssh\visabridge_deploy \| gh secret set DEPLOY_SSH_KEY`) |
| `DEPLOY_HOST` | `visabridge-z3wfj.centralindia.cloudapp.azure.com` | `gh secret set DEPLOY_HOST --body visabridge-z3wfj.centralindia.cloudapp.azure.com` |
| `DEPLOY_KNOWN_HOSTS` | the VM's SSH host key (pins the server so the job cannot be pointed at an impostor) | `ssh-keyscan -t ed25519 visabridge-z3wfj.centralindia.cloudapp.azure.com \| gh secret set DEPLOY_KNOWN_HOSTS` |

No cloud credentials are stored in GitHub: the job never calls Azure, only SSH to the VM.

### Operations

```powershell
az vm deallocate -g rg-visabridge -n vm-visabridge   # stop compute billing (disk and IP still billed)
az vm start      -g rg-visabridge -n vm-visabridge
az group delete  -n rg-visabridge                    # delete everything
```

## Monitoring

Prometheus, Grafana, Loki and Promtail run on the VM in the `monitoring` namespace (applied by the VM admin from
`monitoring/`, not by CD). Full details: [monitoring/README.md](monitoring/README.md).

**Dashboard: https://visabridge-z3wfj.centralindia.cloudapp.azure.com/grafana** (HTTPS). It shows request rate, P95 and P99 latency, 5xx rate, pod and node CPU and memory,
the alert state and live logs with a search box. One alert is defined: API 5xx share above 5% for 2 minutes.

**Access without shared passwords in this repo:**

- There is no anonymous access and no default password. Accounts and passwords are created on the VM by
  `monitoring/bootstrap.sh` from random values and stored only in Kubernetes Secrets.
- Evaluators sign in as the read-only user `evaluator` (Grafana Viewer role: can view, cannot edit or administer). The
  project owner gives them the password over a private channel. The owner reads it on the VM with:

  ```powershell
  ssh -i $HOME\.ssh\visabridge_azure azureuser@visabridge-z3wfj.centralindia.cloudapp.azure.com "kubectl -n monitoring get secret grafana-viewer -o jsonpath='{.data.password}' | base64 -d"
  ```

- To rotate it: `kubectl -n monitoring delete secret grafana-viewer`, then re-run `monitoring/bootstrap.sh`.
- Prometheus and Loki are internal only (no Ingress, NetworkPolicies allow only Grafana and Promtail).

## Tests

```bash
make test         # API unit + integration tests on a real Postgres (test container on 127.0.0.1:55432) + web unit tests
make test-e2e     # Playwright against the running Compose stack
make lint
make verify       # all of the above
```

Windows: `.\scripts\vb.ps1 test`, etc. Common issue: if Docker Desktop is not running, Compose and the test database
fail with `dockerDesktopLinuxEngine ... cannot find the file` — start Docker Desktop and retry.

## Team contributions

Fill in one row per team member.

| Name | Role | Main contributions | Key commits / PRs |
|---|---|---|---|
| | | | |
| | | | |
| | | | |
| | | | |

## Sources

Official sources and the date each dataset was verified are listed in [docs/POLICY_REGISTRY.md](docs/POLICY_REGISTRY.md).
