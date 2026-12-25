import secrets
import time
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import AnyHttpUrl, BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Check, Incident, Service, engine, get_db, init_db, settings
from app.observability import setup_observability


@asynccontextmanager
async def lifespan(_):
    init_db()
    yield


app = FastAPI(title="Sentinel API", lifespan=lifespan)
setup_observability(app, engine)
Db = Annotated[Session, Depends(get_db)]


class ServiceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: AnyHttpUrl


def require_key(key: Annotated[str | None, Security(APIKeyHeader(name="X-API-Key", auto_error=False))]):
    if not secrets.compare_digest((key or "").encode(), settings.api_key.encode()):
        raise HTTPException(401, "Invalid or missing API key")


def find(db: Session, service_id: int) -> Service:
    if service := db.get(Service, service_id):
        return service
    raise HTTPException(404, "Service not found")


def probe(url: str) -> tuple[bool, float]:
    start = time.perf_counter()
    try:
        up = httpx.get(url, timeout=settings.check_timeout).status_code < 400
    except httpx.HTTPError:
        up = False
    return up, round((time.perf_counter() - start) * 1000, 1)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.get("/services")
def list_services(db: Db):
    return db.scalars(select(Service).order_by(Service.id)).all()


@app.post("/services", status_code=201, dependencies=[Depends(require_key)])
def add_service(body: ServiceIn, db: Db):
    service = Service(name=body.name, url=str(body.url))
    db.add(service)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "This name is already used") from None
    db.refresh(service)
    return service


@app.delete("/services/{service_id}", status_code=204, dependencies=[Depends(require_key)])
def delete_service(service_id: int, db: Db):
    db.delete(find(db, service_id))
    db.commit()


@app.get("/services/{service_id}/checks")
def history(service_id: int, db: Db):
    find(db, service_id)
    return db.scalars(select(Check).where(Check.service_id == service_id).order_by(Check.id.desc()).limit(50)).all()


@app.get("/incidents")
def list_incidents(db: Db):
    return db.scalars(select(Incident).order_by(Incident.id.desc()).limit(50)).all()


@app.post("/checks", dependencies=[Depends(require_key)])
def run_checks(db: Db):
    targets = db.execute(select(Service.id, Service.name, Service.url)).all()
    db.commit()  # Release the connection during the network calls.
    results = []
    for service_id, name, url in targets:
        up, ms = probe(url)
        # Lock the service so two simultaneous runs cannot open two incidents.
        if not db.get(Service, service_id, with_for_update=True):
            continue
        db.add(Check(service_id=service_id, up=up, response_ms=ms))
        incident = db.scalar(select(Incident).where(Incident.service_id == service_id, Incident.resolved_at.is_(None)))
        if not up and not incident:
            db.add(Incident(service_id=service_id))
        elif up and incident:
            incident.resolved_at = func.now()
        db.commit()
        results.append({"service": name, "up": up, "response_ms": ms})
    return results