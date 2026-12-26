# Sentinel API

A service monitoring API: it checks registered services, stores their history and opens an incident when one goes down.

**Stack:** FastAPI, PostgreSQL, Docker, GitHub Actions, Prometheus, Grafana, Jaeger, Bandit, OWASP ZAP, Kubernetes (kind)

![Grafana dashboard](docs/evidence/grafana.png)

## Run with Docker Compose

Requires Docker.

```bash
echo "API_KEY=dev-key" > .env
docker compose up --build --detach --wait
```

| Service | Address |
|---|---|
| API documentation | http://localhost:8000/docs |
| Metrics | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090 |
| Grafana dashboard | http://localhost:3000/d/sentinel |
| Jaeger traces | http://localhost:16686 |

Stop everything with `docker compose down`.

## API examples

Write requests need the `X-API-Key` header.

```bash
# Register a service
curl -X POST localhost:8000/services -H "X-API-Key: dev-key" \
  -H "Content-Type: application/json" \
  -d '{"name":"api","url":"http://api:8000/health"}'

# Check every service
curl -X POST localhost:8000/checks -H "X-API-Key: dev-key"

# Read the results
curl localhost:8000/services
curl localhost:8000/services/1/checks
curl localhost:8000/incidents

# Delete a service
curl -X DELETE localhost:8000/services/1 -H "X-API-Key: dev-key"
```

## Run locally and test

Requires Python 3.13 and Docker for the database.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

docker run -d --name sentinel-db -p 5432:5432 \
  -e POSTGRES_USER=sentinel -e POSTGRES_PASSWORD=sentinel -e POSTGRES_DB=sentinel \
  postgres:17-alpine
sleep 5
docker exec sentinel-db createdb -U sentinel sentinel_test

ruff check .
python -m pytest

export DATABASE_URL=postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel
export API_KEY=dev-key
uvicorn app.main:app --reload
```

## Deploy to Kubernetes

Requires Docker, kind and kubectl.

```bash
./scripts/deploy.sh
curl localhost:8080/ready
```

The script creates the cluster, generates the secrets and deploys two API replicas with PostgreSQL. Remove it with `kind delete cluster --name sentinel`.

## Docker image

[amira2627/sentinel-api](https://hub.docker.com/r/amira2627/sentinel-api) on Docker Hub:

```bash
docker pull amira2627/sentinel-api:latest
```

## CI/CD

Every pull request runs the tests, builds the image, scans the code, deploys to a temporary cluster and scans the running API. The image is published from `main` only.

## Security scans

```bash
bandit -r app        # static scan
./scripts/dast.sh    # dynamic scan, needs the Kubernetes deployment
```

## Evidence

Screenshots, logs and scan results are in [docs/evidence](docs/evidence). The project report (in French) is in [docs/rapport-sentinel-api.pdf](docs/rapport-sentinel-api.pdf).
