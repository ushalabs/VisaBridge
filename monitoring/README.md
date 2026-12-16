# Monitoring (Prometheus, Grafana, Loki, Promtail)

Runs next to the app on the single-node K3s VM, in its own `monitoring` namespace. Everything here is applied by the VM
admin with `bootstrap.sh`. **The restricted CI deploy key never deploys this stack** (it can only deploy `k8s/` into the
`visabridge` namespace; see the main README).

| Component | Role | Memory limit |
|---|---|---|
| Prometheus v3.17.0 | scrapes every api pod's `/metrics`, cAdvisor (pod CPU/memory), node-exporter; evaluates the alert; 7 day / 3 GB retention | 512 Mi |
| node-exporter v1.13.1 | node CPU, memory, disk | 64 Mi |
| Loki 3.7.11 | logs, filesystem storage, 72 h retention | 512 Mi |
| Promtail 3.6.0 | ships every pod's container logs to Loki | 128 Mi |
| Grafana 13.4.0 | dashboard, the only public component | 384 Mi |

Limits total about 1.6 GB; measured use is about 400 MB, on a node that has about 5 GB available with the app running.

## Exposure and access

- Only Grafana is reachable from the internet: **https://visabridge-z3wfj.centralindia.cloudapp.azure.com/grafana**
  (Traefik, Let's Encrypt certificate, secure cookies, no anonymous access, sign-up off).
- Prometheus and Loki are `ClusterIP` services with no Ingress, and NetworkPolicies let only Grafana (and Promtail for Loki)
  connect. The NSG allows only ports 22, 80 and 443, so node-exporter's host port 9100 is not reachable either.
- No default or committed passwords. `bootstrap.sh` generates two random passwords on the VM and stores them only in
  Kubernetes Secrets in the `monitoring` namespace: `grafana-admin` (user `vbadmin`) and `grafana-viewer` (user `evaluator`).
- The `evaluator` user has the **Viewer** role: it can open the dashboard and run its queries, and it cannot edit dashboards,
  change data sources or list users (verified: 403). The dashboard itself is provisioned from `dashboards/visabridge.json`
  and is not editable in the UI.

Read the evaluator password on the VM (as the admin, over SSH) and pass it to the evaluator over a private channel:

```powershell
ssh -i $HOME\.ssh\visabridge_azure azureuser@visabridge-z3wfj.centralindia.cloudapp.azure.com "kubectl -n monitoring get secret grafana-viewer -o jsonpath='{.data.password}' | base64 -d"
```

Rotate it by deleting the Secret and re-running `bootstrap.sh`: `kubectl -n monitoring delete secret grafana-viewer`.

## Install / update

```powershell
# from the repo root
tar czf - monitoring | ssh -i $HOME\.ssh\visabridge_azure azureuser@<fqdn> "rm -rf ~/mon && mkdir ~/mon && tar xzf - -C ~/mon"
ssh -i $HOME\.ssh\visabridge_azure azureuser@<fqdn> "bash ~/mon/monitoring/bootstrap.sh"
```

Safe to re-run. A new dashboard JSON is picked up by Grafana within about a minute without a restart.

## Dashboard

`dashboards/visabridge.json` (uid `visabridge-overview`) is the JSON exported from the running Grafana. Panels: API pods up,
request rate (total and by status class), 5xx rate, P95 and P99 latency (from the API's own
`vb_http_request_seconds` histogram), alert state, pod CPU and memory, node CPU and memory, and a live Loki log panel
(`` {namespace="visabridge"} |= `$search` ``, refreshes every 5 s). The **Log search** text box at the top filters
that panel to lines containing the text (case-sensitive, literal; empty shows everything). It is a LogQL raw string, so
quotes and backslashes in the search need no escaping. Latency, rate and error panels read the API metrics, which are kept in
memory per pod, so a restarted pod starts its counters at zero (Prometheus handles this in `rate()`).

## The alert

`HighErrorRate5xx` (in `prometheus.yaml`): the share of API responses with status 5xx, over all api pods, above 5% for 2 minutes.
It is visible in Prometheus (`/alerts`, internal only) and as the "Alert" panel in the dashboard (`ALERTS` series). There is no
Alertmanager or notification channel: it shows state, it does not page anyone.

### Safe test

`test/alert-test.sh` (run on the VM) starts `test/canary.yaml`, sends it requests until the alert is pending and then firing,
deletes the canary and waits for the alert to resolve. The canary is a throw-away API pod in the `monitoring` namespace with its
own empty Postgres sidecar (random per-run password, stub table), so `/metrics` works but `/health/ready` answers 503.
It is behind no Service or Ingress, holds no secrets, never touches the real database and gets no real traffic, so the live
app is unaffected.

Result of the run (VM log, UTC):

```
before: no active alerts
20:16:57 HighErrorRate5xx=pending
...
20:18:56 HighErrorRate5xx=firing
RESULT: alert FIRING
canary removed; waiting for the alert to resolve...
after: no active alerts
```
