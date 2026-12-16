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

Monitoring (`monitoring/`) and continuous deployment to Azure: see below.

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

## Live hosting on Azure (K3s) and continuous deployment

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

### Monitoring

Prometheus, Grafana, Loki and Promtail run on the VM from `monitoring/` (applied by the admin, not by CD). The dashboard is at 
https://visabridge-z3wfj.centralindia.cloudapp.azure.com/grafana for a read-only `evaluator` user. See [monitoring/README.md](monitoring/README.md).

### Operations

```powershell
az vm deallocate -g rg-visabridge -n vm-visabridge   # stop compute billing (disk and IP still billed)
az vm start      -g rg-visabridge -n vm-visabridge
az group delete  -n rg-visabridge                    # delete everything
```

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
