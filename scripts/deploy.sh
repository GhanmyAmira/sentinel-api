#!/usr/bin/env bash
# Build the image and deploy it to a local kind cluster. Used on a laptop and in CI.
set -euo pipefail
cd "$(dirname "$0")/.."

docker build --provenance=false -t sentinel-api:local .
if ! grep -qx sentinel <<< "$(kind get clusters)"; then
  kind create cluster --name sentinel --config k8s/kind-config.yaml
fi
kubectl config use-context kind-sentinel
kind load docker-image sentinel-api:local --name sentinel

# The secrets are generated once and never stored in Git.
if ! kubectl get secret sentinel >/dev/null 2>&1; then
  kubectl create secret generic sentinel \
    --from-literal=api-key="$(openssl rand -hex 16)" \
    --from-literal=db-password="$(openssl rand -hex 16)"
fi

kubectl apply -f k8s/manifests
kubectl rollout restart deployment/api
kubectl rollout status statefulset/db --timeout=240s
kubectl rollout status deployment/api --timeout=240s
curl --fail --silent --show-error --retry 10 --retry-delay 2 --retry-all-errors http://localhost:8080/ready
echo
