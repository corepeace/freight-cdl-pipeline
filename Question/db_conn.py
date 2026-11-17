"""Shared live-database connection helper for ANLY 615 Question scripts.

Connects to the project Aiven MySQL database via SQLAlchemy + PyMySQL with TLS.
Credentials are read from DATABASE_URL or CrossWalk/aiven_config.env.
"""

import os
import ssl
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
CONFIG_FILE = PROJECT_DIR / "CrossWalk" / "aiven_config.env"


def get_engine():
    """Build the Aiven MySQL engine from DATABASE_URL or aiven_config.env."""
    if os.getenv("DATABASE_URL"):
        url = make_url(os.environ["DATABASE_URL"])
    else:
        if not CONFIG_FILE.is_file():
            raise FileNotFoundError(
                f"Missing configuration file at {CONFIG_FILE}. Set DATABASE_URL "
                "or create CrossWalk/aiven_config.env with database credentials."
            )
        settings = {}
        for line in CONFIG_FILE.read_text(encoding="utf-8").splitlines():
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

    # Aiven MySQL requires TLS/SSL encryption
    if os.getenv("MYSQL_SSL_CA"):
        ssl_context = ssl.create_default_context(cafile=os.environ["MYSQL_SSL_CA"])
    else:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    return create_engine(url, connect_args={"ssl": ssl_context})
