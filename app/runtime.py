import os
import subprocess
from urllib.parse import quote


def main() -> None:
    database_password = os.getenv("POSTGRES_PASSWORD")
    if database_password is not None:
        encoded_password = quote(database_password, safe="")
        os.environ["DATABASE_URL"] = (
            "postgresql+psycopg://bdp_app:"
            f"{encoded_password}@db:5432/bdp_orders"
        )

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
