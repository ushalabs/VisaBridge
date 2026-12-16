#!/usr/bin/env bash
# Run ON the VM as admin:  bash monitoring/test/alert-test.sh
# Starts the canary, sends it requests that fail with 503 until HighErrorRate5xx has been pending and then FIRING in
# Prometheus (needs > 5% 5xx for 2 minutes), prints the state, then deletes the canary and waits for the alert to resolve.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
here="$(cd "$(dirname "$0")" && pwd)"
state() { kubectl -n monitoring exec deploy/prometheus -- wget -qO- 'http://localhost:9090/api/v1/alerts' | python3 -c '
import sys, json
a = json.load(sys.stdin)["data"]["alerts"]
print(",".join("%s=%s" % (x["labels"]["alertname"], x["state"]) for x in a) or "no active alerts")'; }
cleanup() { kubectl -n monitoring delete pod api-canary --ignore-not-found --wait=false >/dev/null; kubectl -n monitoring delete secret canary-db --ignore-not-found >/dev/null; }
trap cleanup EXIT

echo "before: $(state)"
kubectl -n monitoring create secret generic canary-db --from-literal=password="$(openssl rand -hex 16)" --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f "$here/canary.yaml"
kubectl -n monitoring wait --for=condition=PodScheduled pod/api-canary --timeout=60s
for i in $(seq 1 60); do ip="$(kubectl -n monitoring get pod api-canary -o jsonpath='{.status.podIP}')"; [[ -n "$ip" ]] && curl -s -o /dev/null "http://$ip:8000/health/live" && break; sleep 2; done
echo "canary at $ip, live=$(curl -s -o /dev/null -w '%{http_code}' http://$ip:8000/health/live) ready=$(curl -s -o /dev/null -w '%{http_code}' http://$ip:8000/health/ready)"
end=$((SECONDS + 420)); seen_firing=0
while (( SECONDS < end )); do
  for _ in $(seq 1 10); do curl -s -o /dev/null "http://$ip:8000/health/ready"; done   # ~5 req/s of 503s
  s="$(state)"; echo "$(date +%T) $s"
  [[ "$s" == *HighErrorRate5xx=firing* ]] && { seen_firing=1; break; }
  sleep 2
done
(( seen_firing )) && echo "RESULT: alert FIRING" || { echo "RESULT: alert did not fire"; exit 1; }
cleanup
echo "canary removed; waiting for the alert to resolve..."
for i in $(seq 1 40); do s="$(state)"; [[ "$s" != *HighErrorRate5xx* ]] && break; sleep 10; done
echo "after: $(state)"
