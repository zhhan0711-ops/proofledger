import os
import asyncio
from pathlib import Path
import subprocess
import sys


def _configure_isolated_postgres_test_database() -> None:
    """Create a disposable database before application modules initialise.

    PostgreSQL integration tests must never share the long-lived Docker
    ``proofledger`` database used by the local Sandbox UI.  The conftest file
    is imported before test modules import ``app.database``, so this is the
    safe point to select and migrate the isolated test database.
    """
    from sqlalchemy.engine import make_url
    import psycopg
    from psycopg import sql

    application_url = make_url(os.environ["DATABASE_URL"])
    test_database = os.getenv("TEST_POSTGRES_DB", "proofledger_test")
    if not test_database.endswith("_test"):
        raise RuntimeError("TEST_POSTGRES_DB must end in '_test' to protect non-test data")

    admin_url = application_url.set(database="postgres").render_as_string(hide_password=False)
    # psycopg receives a PostgreSQL URL rather than SQLAlchemy's driver URL.
    admin_url = admin_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(admin_url, autocommit=True) as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(test_database)))
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_database)))

    test_url = application_url.set(database=test_database).render_as_string(hide_password=False)
    os.environ["DATABASE_URL"] = test_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1],
        env=os.environ.copy(),
        check=True,
    )


if os.getenv("RUN_POSTGRES_INTEGRATION") != "true":
    os.environ["DATABASE_URL"] = "sqlite://"
else:
    _configure_isolated_postgres_test_database()
# A selector loop keeps the Windows-only lifespan reproduction utility stable.
# The application tests themselves use the explicit-lifespan httpx client.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
