import os

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

engine = create_engine(
    os.environ.get("DATABASE_URL")
    or URL.create(
        "postgresql+psycopg",
        username=os.environ.get("PGUSER", "loglens"),
        password=os.environ.get("PGPASSWORD", "loglens-local"),
        host=os.environ.get("PGHOST", "localhost"),
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "loglens"),
    ),
    pool_pre_ping=True,
    connect_args={"options": "-c timezone=UTC"},
)


def session():
    with Session(engine) as db:
        yield db
