#!/usr/bin/env python3
"""Write a private curl config for failure alerts without exposing the URL in argv."""

import os
import sys


def curl_quote(value: str) -> str:
    if any(char in value for char in "\r\n\x00"):
        raise ValueError("Alert configuration values may not contain line breaks")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: write-curl-config.py OUTPUT_FILE")

    alert_url = sys.stdin.read()
    if not alert_url.startswith("https://"):
        raise SystemExit("BACKUP_ALERT_WEBHOOK must use HTTPS")

    contents = "\n".join(
        (
            f"url = {curl_quote(alert_url)}",
            'request = "POST"',
            'header = "Content-Type: application/json"',
            'data = "{\\"text\\":\\"BDP database backup failed; inspect the protected backup log.\\"}"',
            "fail",
            "silent",
            "show-error",
            "max-time = 10",
            "",
        )
    )
    file_descriptor = os.open(
        sys.argv[1],
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    os.fchmod(file_descriptor, 0o600)
    with os.fdopen(file_descriptor, "w", encoding="utf-8") as config_file:
        config_file.write(contents)


if __name__ == "__main__":
    main()
