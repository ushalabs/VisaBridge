#!/usr/bin/env bash
# ADMIN script: run ON the K3s VM as the admin user (it needs the cluster-admin kubeconfig; the CI deploy key cannot and
# must not deploy this stack). From a copy of the repo's monitoring/ directory:
#   bash monitoring/bootstrap.sh
# Creates the Grafana admin and read-only "evaluator" passwords as random values stored ONLY in Kubernetes Secrets
# (nothing in git), applies the stack, and creates the evaluator user. Safe to re-run; existing passwords are kept.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
here="$(cd "$(dirname "$0")" && pwd)"
rand() { openssl rand -base64 24 | tr -d '/+=' | cut -c1-24; }

kubectl apply -f "$here/namespace.yaml"
kubectl -n monitoring get secret grafana-admin >/dev/null 2>&1 || \
  kubectl -n monitoring create secret generic grafana-admin --from-literal=username=vbadmin --from-literal=password="$(rand)"
kubectl -n monitoring get secret grafana-viewer >/dev/null 2>&1 || \
  kubectl -n monitoring create secret generic grafana-viewer --from-literal=username=evaluator --from-literal=password="$(rand)"

kubectl apply -k "$here"
for d in prometheus loki grafana; do kubectl -n monitoring rollout status "deploy/$d" --timeout=300s; done
kubectl -n monitoring rollout status ds/promtail --timeout=120s
kubectl -n monitoring rollout status ds/node-exporter --timeout=120s

# Create (or reset) the read-only evaluator user through Grafana's API on a temporary local port-forward.
get() { kubectl -n monitoring get secret "$1" -o jsonpath="{.data.$2}" | base64 -d; }
AU="$(get grafana-admin username)"; AP="$(get grafana-admin password)"; VU="$(get grafana-viewer username)"; VP="$(get grafana-viewer password)"
kubectl -n monitoring port-forward svc/grafana 13000:3000 >/dev/null 2>&1 & pf=$!
trap 'kill $pf 2>/dev/null || true' EXIT
for i in $(seq 1 30); do curl -fsS -o /dev/null http://127.0.0.1:13000/grafana/api/health && break; sleep 1; done
api() { curl -fsS -u "$AU:$AP" -H 'Content-Type: application/json' "$@"; }
B=http://127.0.0.1:13000/grafana/api
if id="$(api "$B/users/lookup?loginOrEmail=$VU" 2>/dev/null | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])' 2>/dev/null)"; then
  api -X PUT "$B/admin/users/$id/password" -d "{\"password\":\"$VP\"}" >/dev/null
  echo "evaluator user exists; password reset to the stored secret"
else
  api -X POST "$B/admin/users" -d "{\"name\":\"Evaluator (read-only)\",\"login\":\"$VU\",\"password\":\"$VP\"}" >/dev/null
  echo "evaluator user created"
fi
echo "bootstrap complete. Credentials live only in the Secrets grafana-admin and grafana-viewer (namespace monitoring)."
