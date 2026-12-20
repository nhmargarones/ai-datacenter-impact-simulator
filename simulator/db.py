"""Database helpers: connect to MySQL and create the tables."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import create_engine, text

from .config import DB_URL, ROOT

SCHEMA_FILE = ROOT / "db" / "schema.sql"


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}


def _connect_args(url: str) -> dict:
    """Cloud databases (e.g. TiDB Cloud) require an encrypted (TLS) connection;
    a local MySQL does not. Use the certifi certificate bundle for the cloud."""
    host = urlsplit(url).hostname or ""
    if host in LOCAL_HOSTS:
        return {}
    import certifi
    return {"ssl": {"ca": certifi.where()}}


@lru_cache(maxsize=None)
def _engine(url: str):
    # pool_recycle/pre_ping: cloud databases close idle connections after a few minutes
    return create_engine(url, future=True, pool_pre_ping=True, pool_recycle=280,
                         connect_args=_connect_args(url))


def get_engine(url: str = DB_URL):
    """One shared connection pool per database address."""
    return _engine(url)


def ensure_database(url: str = DB_URL) -> None:
    """Create the database itself (e.g. dc_simulator) if it does not exist yet."""
    parts = urlsplit(url)
    db_name = parts.path.lstrip("/")
    server_url = urlunsplit((parts.scheme, parts.netloc, "/", parts.query, ""))
    with create_engine(server_url, connect_args=_connect_args(url)).connect() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4"))


def create_schema(engine=None) -> None:
    """Run db/schema.sql one statement at a time."""
    engine = engine or get_engine()
    sql = SCHEMA_FILE.read_text()
    # strip comment lines, then split on semicolons
    body = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    with engine.begin() as conn:
        for stmt in body.split(";"):
            if stmt.strip():
                conn.execute(text(stmt))


def replace_rows(engine, table: str, df, delete_where: str | None = None) -> int:
    """Delete old rows then insert df, so re-running a loader is safe."""
    with engine.begin() as conn:
        conn.execute(text(f"DELETE FROM {table}" + (f" WHERE {delete_where}" if delete_where else "")))
        df.to_sql(table, conn, if_exists="append", index=False, method="multi", chunksize=500)
    return len(df)
