import os
import subprocess

from sqlalchemy.engine import URL


def configure_database_url() -> None:
    database_host = os.getenv("DATABASE_HOST")
    if database_host:
        database_password = os.getenv("POSTGRES_PASSWORD")
        if not database_password:
            raise RuntimeError(
                "POSTGRES_PASSWORD is required when DATABASE_HOST is configured"
            )
        database_user = os.getenv("POSTGRES_USER", "bdp_app")
        database_name = os.getenv("POSTGRES_DB", "bdp_orders")
        database_port = int(os.getenv("POSTGRES_PORT", "5432"))
        os.environ["DATABASE_URL"] = URL.create(
            drivername="postgresql+psycopg",
            username=database_user,
            password=database_password,
            host=database_host,
            port=database_port,
            database=database_name,
        ).render_as_string(hide_password=False)


def main() -> None:
    configure_database_url()
    subprocess.run(
        ["/app/.venv/bin/alembic", "upgrade", "head"],
        check=True,
    )
    uvicorn = "/app/.venv/bin/uvicorn"
    os.execv(
        uvicorn,
        [uvicorn, "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
    )


if __name__ == "__main__":
    main()
