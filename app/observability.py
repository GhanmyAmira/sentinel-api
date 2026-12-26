import json
import logging
import os
import time
import traceback

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter("http_requests_total", "Number of requests", ["method", "path", "status"])
DURATION = Histogram("http_request_duration_seconds", "Response time", ["method", "path"])

log = logging.getLogger("sentinel")
log.setLevel(logging.INFO)
log.addHandler(logging.StreamHandler())


def setup_observability(app: FastAPI, engine):
    provider = TracerProvider(resource=Resource.create({"service.name": "sentinel-api"}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    SQLAlchemyInstrumentor().instrument(engine=engine)
    HTTPXClientInstrumentor().instrument()

    @app.middleware("http")
    async def observe(request: Request, call_next):
        start, error = time.perf_counter(), None
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - every failure must be logged
            error = traceback.format_exc()
            response = JSONResponse({"detail": "Internal server error"}, 500)
        seconds = time.perf_counter() - start
        # Use the route template, so each ID does not create a new time series.
        path = getattr(request.scope.get("route"), "path", "unmatched")
        REQUESTS.labels(request.method, path, response.status_code).inc()
        DURATION.labels(request.method, path).observe(seconds)
        trace_id = trace.format_trace_id(trace.get_current_span().get_span_context().trace_id)
        entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "level": "ERROR" if error else "INFO"}
        entry |= {"method": request.method, "path": request.url.path, "status": response.status_code}
        entry |= {"duration_ms": round(seconds * 1000, 1), "trace_id": trace_id}
        log.log(logging.ERROR if error else logging.INFO, json.dumps(entry | ({"error": error} if error else {})))
        response.headers["X-Trace-Id"] = trace_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    FastAPIInstrumentor.instrument_app(app, excluded_urls="metrics,health")
