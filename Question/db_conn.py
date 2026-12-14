"""Shared live-database connection helper for Freight–Labor Analytics modules.

Connects to the project MySQL database (Azure or Aiven) via SQLAlchemy + PyMySQL with TLS.
Credentials are read from DATABASE_URL, CrossWalk/db_config.env, or CrossWalk/aiven_config.env.
"""

import os
import ssl
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
CONFIG_CANDIDATES = (
    PROJECT_DIR / "CrossWalk" / "db_config.env",
    PROJECT_DIR / "CrossWalk" / "aiven_config.env",
)


def get_engine():
    """Build the MySQL engine from DATABASE_URL or db_config.env / aiven_config.env."""
    if os.getenv("DATABASE_URL"):
        url = make_url(os.environ["DATABASE_URL"])
    else:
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
        url = URL.create(
            "mysql+pymysql",
            username=settings["DB_USER"],
            password=settings["DB_PASSWORD"],
            host=settings["DB_HOST"],
            port=int(settings["DB_PORT"]),
            database=settings["DB_NAME"],
        )

    # Cloud MySQL (Azure / Aiven) requires TLS/SSL encryption
    if os.getenv("MYSQL_SSL_CA"):
        ssl_context = ssl.create_default_context(cafile=os.environ["MYSQL_SSL_CA"])
    else:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    return create_engine(url, connect_args={"ssl": ssl_context})
