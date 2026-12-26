#!/usr/bin/env bash
# Scan the deployed API with OWASP ZAP, using its OpenAPI description.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p zap && chmod 777 zap
# -I: warnings are reported but do not fail the pipeline.
docker run --rm --network host -v "$PWD/zap:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable \
  zap-api-scan.py -t http://localhost:8080/openapi.json -f openapi -r zap-report.html -I
