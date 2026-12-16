#!/usr/bin/env bash
# Deploy one release ON the K3s VM. Called by the CD job over SSH after it copies k8s/ to a temp directory:
#   bash k8s/overlays/azure/deploy.sh <image-tag>      e.g. the 7-character commit SHA CI pushed
# Order: pin tag -> delete the finished migration Job -> apply -> wait for migration -> wait for rollouts.
# New pods hold in an init container until the schema is at head and old pods keep serving until new ones are Ready
# (maxUnavailable 0), so web and API stay up. Migrations must therefore stay backward compatible with the previous
# release (expand/contract).
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
TAG="${1:?usage: deploy.sh <image-tag>}"
[[ "$TAG" =~ ^[A-Za-z0-9._-]{1,128}$ ]] || { echo "bad tag"; exit 2; }
src="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
cp -r "$src/../../." "$work/"      # base + overlays
sed -i "s/newTag: [^ ]*/newTag: \"${TAG}\"/" "$work/overlays/azure/kustomization.yaml"
NS=visabridge

kubectl -n "$NS" get secret visabridge-secrets >/dev/null || { echo "run bootstrap.sh first (secret missing)"; exit 1; }
kubectl -n "$NS" delete job visabridge-migrate --ignore-not-found --wait=true
kubectl apply -k "$work/overlays/azure"
kubectl -n "$NS" wait --for=condition=complete job/visabridge-migrate --timeout=600s || {
  kubectl -n "$NS" logs job/visabridge-migrate --all-containers --tail=50; exit 1; }
for d in api web worker scheduler; do
  kubectl -n "$NS" rollout status "deploy/visabridge-$d" --timeout=600s
done
kubectl -n "$NS" get pods
echo "deployed tag ${TAG}"
