#!/usr/bin/env python3
"""Write a protected libpq service section from a URL supplied in the environment."""

import os
import sys
from urllib.parse import parse_qsl, unquote, urlsplit


def quote_conninfo(value: str) -> str:
    if any(char in value for char in "\r\n\x00"):
        raise ValueError("PostgreSQL connection values may not contain line breaks")
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: write-pg-service.py SERVICE_FILE SERVICE_NAME")

    service_path, service_name = sys.argv[1:]
    if not service_name.isascii() or not service_name.replace("_", "").isalnum():
        raise SystemExit("Service name must contain only ASCII letters, numbers, and '_'")

    parsed = urlsplit(os.environ["PG_SERVICE_URL"])
    if parsed.scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise SystemExit("PostgreSQL URL must use a PostgreSQL scheme")
    if not parsed.hostname or not parsed.username or not parsed.path.strip("/"):
        raise SystemExit("PostgreSQL URL must specify host, user and database")
    if parsed.fragment:
        raise SystemExit("PostgreSQL URL must not contain a fragment")

    values = {
        "host": parsed.hostname,
        "port": str(parsed.port or 5432),
        "dbname": unquote(parsed.path.lstrip("/")),
        "user": unquote(parsed.username),
    }
    if parsed.password is not None:
        values["password"] = unquote(parsed.password)

    allowed_query_keys = {
        "application_name",
        "channel_binding",
        "connect_timeout",
        "gssencmode",
        "keepalives",
        "keepalives_count",
        "keepalives_idle",
        "keepalives_interval",
        "options",
        "sslcert",
        "sslcrl",
        "sslcrldir",
        "sslkey",
        "sslmode",
        "sslpassword",
        "sslrootcert",
        "target_session_attrs",
        "tcp_user_timeout",
    }
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        if key not in allowed_query_keys or key in values:
            raise SystemExit(f"Unsupported PostgreSQL URL parameter: {key}")
        values[key] = value

    with open(service_path, "w", encoding="utf-8") as service_file:
        service_file.write(f"[{service_name}]\n")
        for key, value in values.items():
            service_file.write(f"{key}={quote_conninfo(value)}\n")
    os.chmod(service_path, 0o600)
    print(values["dbname"])


if __name__ == "__main__":
    main()
