from datetime import datetime

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import ForeignKey, create_engine, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str
    api_key: str
    check_timeout: float = 5


settings = Settings()
engine = create_engine(settings.database_url, pool_pre_ping=True)


class Base(DeclarativeBase):
    pass


class Service(Base):
    __tablename__ = "services"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    url: Mapped[str]


class Check(Base):
    __tablename__ = "checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), index=True)
    up: Mapped[bool]
    response_ms: Mapped[float]
    checked_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), index=True)
    opened_at: Mapped[datetime] = mapped_column(server_default=func.now())
    resolved_at: Mapped[datetime | None]


def init_db():
    with engine.begin() as conn:
        # Only one replica creates the tables at a time.
        conn.execute(text("SELECT pg_advisory_xact_lock(1)"))
        Base.metadata.create_all(conn)


def get_db():
    with Session(engine) as session:
        yield session