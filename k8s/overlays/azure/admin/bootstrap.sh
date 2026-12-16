#!/usr/bin/env bash
# ADMIN setup, run ON the K3s VM as the admin user (sudo) from a copy of this directory:
#   DEPLOY_PUBKEY="ssh-ed25519 AAAA... visabridge-ci-deploy" bash admin/bootstrap.sh
# Installs cert-manager and the Let's Encrypt issuer, creates the namespace (with its Pod Security label), the application
# Secret (random values generated here, never in git or GitHub), and the restricted CI deploy identity: a namespace-scoped
# ServiceAccount/kubeconfig, a no-sudo "vbdeploy" user, the fixed root-owned /usr/local/bin/vb-deploy, and the forced-command
# authorized_keys entry. Safe to re-run; existing secrets are left untouched. Re-run it to update vb-deploy.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
CERT_MANAGER_VERSION=v1.21.3
here="$(cd "$(dirname "$0")" && pwd)"
base="$here/../../../base"

kubectl apply -f "https://github.com/cert-manager/cert-manager/releases/download/${CERT_MANAGER_VERSION}/cert-manager.yaml"
kubectl -n cert-manager rollout status deploy/cert-manager-webhook --timeout=300s
kubectl apply -f "$here/clusterissuer.yaml"

kubectl apply -f "$base/namespace.yaml"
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

# --- restricted CI deploy identity ---
kubectl apply -f "$here/deployer-rbac.yaml"
for i in $(seq 1 30); do
  token="$(kubectl -n visabridge get secret vb-deployer-token -o jsonpath='{.data.token}' | base64 -d)"; [[ -n "$token" ]] && break; sleep 1
done
[[ -n "$token" ]] || { echo "no deployer token"; exit 1; }
ca="$(kubectl -n visabridge get secret vb-deployer-token -o jsonpath='{.data.ca\.crt}')"

id vbdeploy >/dev/null 2>&1 || sudo useradd --create-home --shell /bin/bash --comment "CI deploy (restricted)" vbdeploy
sudo passwd -l vbdeploy >/dev/null
sudo install -d -m 700 -o vbdeploy -g vbdeploy /home/vbdeploy/.kube /home/vbdeploy/.ssh
sudo tee /home/vbdeploy/.kube/config >/dev/null <<YAML
apiVersion: v1
kind: Config
clusters: [{name: k3s, cluster: {server: "https://127.0.0.1:6443", certificate-authority-data: "$ca"}}]
users: [{name: vb-deployer, user: {token: "$token"}}]
contexts: [{name: deploy, context: {cluster: k3s, user: vb-deployer, namespace: visabridge}}]
current-context: deploy
YAML
sudo chown vbdeploy:vbdeploy /home/vbdeploy/.kube/config; sudo chmod 600 /home/vbdeploy/.kube/config

sudo install -m 755 -o root -g root "$here/vb-deploy" /usr/local/bin/vb-deploy
if [[ -n "${DEPLOY_PUBKEY:-}" ]]; then
  echo "restrict,command=\"/usr/local/bin/vb-deploy\" ${DEPLOY_PUBKEY}" | sudo tee /home/vbdeploy/.ssh/authorized_keys >/dev/null
  sudo chown vbdeploy:vbdeploy /home/vbdeploy/.ssh/authorized_keys; sudo chmod 600 /home/vbdeploy/.ssh/authorized_keys
fi
echo "bootstrap complete"
