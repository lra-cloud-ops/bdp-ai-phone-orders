import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/write-curl-config.py"


def test_alert_curl_config_keeps_webhook_out_of_arguments_and_restricts_permissions(
    tmp_path,
):
    config_path = tmp_path / "curl.conf"
    webhook_url = "https://alerts.example.test/hook/secret-token"
    environment = dict(os.environ)
    environment.pop("BACKUP_ALERT_WEBHOOK", None)

    process_args = [sys.executable, str(SCRIPT), str(config_path)]
    subprocess.run(
        process_args,
        check=True,
        env=environment,
        input=webhook_url,
        capture_output=True,
        text=True,
    )

    config_text = config_path.read_text(encoding="utf-8")
    assert f'url = "{webhook_url}"' in config_text
    assert 'request = "POST"' in config_text
    assert webhook_url not in " ".join(process_args)
    assert config_path.stat().st_mode & 0o777 == 0o600


def test_alert_curl_config_rejects_non_https_webhooks(tmp_path):
    config_path = tmp_path / "curl.conf"
    environment = dict(os.environ)
    environment.pop("BACKUP_ALERT_WEBHOOK", None)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(config_path)],
        check=False,
        env=environment,
        input="http://alerts.example.test/hook",
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "must use HTTPS" in result.stderr


@pytest.mark.parametrize(
    "webhook_url",
    ["https://alerts.test/a\nurl", "https://alerts.test/a\rurl"],
)
def test_alert_curl_config_rejects_line_breaks(tmp_path, webhook_url):
    config_path = tmp_path / "curl.conf"
    environment = dict(os.environ)
    environment.pop("BACKUP_ALERT_WEBHOOK", None)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(config_path)],
        check=False,
        env=environment,
        input=webhook_url,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "line breaks" in result.stderr
