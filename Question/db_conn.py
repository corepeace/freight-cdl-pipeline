"""Shared live-database connection helper for Freight–Labor Analytics modules.

Connects to the project MySQL database (Azure or Aiven) via pure-Python PyMySQL with TLS
(and optional lazy SQLAlchemy engine support when needed).
Credentials are read from DATABASE_URL, CrossWalk/db_config.env, or CrossWalk/aiven_config.env.
"""

import os
import ssl
from pathlib import Path
from urllib.parse import unquote, urlparse

import pymysql

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
CONFIG_CANDIDATES = (
    PROJECT_DIR / "CrossWalk" / "db_config.env",
    PROJECT_DIR / "CrossWalk" / "aiven_config.env",
)


def _resolve_ca_path(ca_path: str) -> str:
    """Resolve a CA certificate path, treating relative paths as project-root relative."""
    p = Path(ca_path)
    if p.is_absolute() or p.is_file():
        return str(p)
    rel = PROJECT_DIR / p
    return str(rel) if rel.is_file() else ca_path


def _ssl_context(ca_path: str | None = None) -> ssl.SSLContext:
    """Build TLS context matching Azure / Aiven MySQL requirements."""
    resolved = ca_path or os.getenv("MYSQL_SSL_CA")
    if resolved:
        ctx = ssl.create_default_context(cafile=_resolve_ca_path(resolved))
        ctx.check_hostname = True
        ctx.verify_mode = ssl.CERT_REQUIRED
        return ctx
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    return ssl_context


def _read_db_params() -> dict:
    """Resolve host, port, user, password, database, and optional ssl_ca."""
    if os.getenv("DATABASE_URL"):
        parsed = urlparse(os.environ["DATABASE_URL"])
        return {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 3306,
            "user": unquote(parsed.username or ""),
            "password": unquote(parsed.password or ""),
            "database": parsed.path.lstrip("/"),
            "ssl_ca": os.getenv("MYSQL_SSL_CA"),
        }

    config_file = next((p for p in CONFIG_CANDIDATES if p.is_file()), None)
    if config_file is None:
        raise FileNotFoundError(
            f"Missing configuration file at {CONFIG_CANDIDATES[0]}. Set DATABASE_URL "
            "or create CrossWalk/db_config.env with database credentials."
        )
    settings = {}
    for line in config_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip().strip('"').strip("'")
    return {
        "host": settings["DB_HOST"],
        "port": int(settings["DB_PORT"]),
        "user": settings["DB_USER"],
        "password": settings["DB_PASSWORD"],
        "database": settings["DB_NAME"],
        "ssl_ca": os.getenv("MYSQL_SSL_CA") or settings.get("MYSQL_SSL_CA"),
    }


def get_connection():
    """Return a pure-Python PyMySQL connection (avoids native C-extension DLL blocks)."""
    params = _read_db_params()
    return pymysql.connect(
        host=params["host"],
        port=params["port"],
        user=params["user"],
        password=params["password"],
        database=params["database"],
        ssl=_ssl_context(params.get("ssl_ca")),
    )


def get_engine():
    """Build a SQLAlchemy MySQL engine lazily for scripts requiring an Engine instance."""
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL

    params = _read_db_params()
    url = URL.create(
        "mysql+pymysql",
        username=params["user"],
        password=params["password"],
        host=params["host"],
        port=params["port"],
        database=params["database"],
    )
    return create_engine(url, connect_args={"ssl": _ssl_context(params.get("ssl_ca"))})
