#!/usr/bin/env bash
# One-time setup, run ON the K3s VM from a checkout/copy of k8s/overlays/azure:
#   bash bootstrap.sh
# Installs cert-manager, the Let's Encrypt issuer and the application Secret (random values generated here;
# nothing is written to git or to GitHub). Safe to re-run: existing secrets are left untouched.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
CERT_MANAGER_VERSION=v1.21.3
here="$(cd "$(dirname "$0")" && pwd)"

kubectl apply -f "https://github.com/cert-manager/cert-manager/releases/download/${CERT_MANAGER_VERSION}/cert-manager.yaml"
kubectl -n cert-manager rollout status deploy/cert-manager-webhook --timeout=300s
kubectl apply -f "$here/clusterissuer.yaml"

kubectl get ns visabridge >/dev/null 2>&1 || kubectl create namespace visabridge
if ! kubectl -n visabridge get secret visabridge-secrets >/dev/null 2>&1; then
  kubectl -n visabridge create secret generic visabridge-secrets \
    --from-literal=db-password="$(openssl rand -hex 24)" \
    --from-literal=field-encryption-key="$(openssl rand -base64 32 | tr '+/' '-_')" \
    --from-literal=billing-webhook-secret="$(openssl rand -hex 24)"
  echo "created secret visabridge-secrets"
fi
# Only if the GHCR packages are private (the images are pulled anonymously otherwise):
#   kubectl -n visabridge create secret docker-registry ghcr-pull --docker-server=ghcr.io \
#     --docker-username=<github-user> --docker-password=<token with read:packages>
