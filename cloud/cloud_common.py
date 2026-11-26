"""Small helpers shared by the cloud scripts: read cloud/.env.cloud and make JSON HTTP calls.

Standard library only, so the scripts run anywhere the simulator runs.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

CLOUD_DIR = Path(__file__).resolve().parent
REPO_DIR = CLOUD_DIR.parent
ENV_FILE = CLOUD_DIR / ".env.cloud"


def load_env(path: Path = ENV_FILE) -> dict[str, str]:
    """KEY=VALUE lines from .env.cloud; real environment variables take precedence."""
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"').strip("'")
    values.update({k: v for k, v in os.environ.items() if k in values or k.startswith(("INFLUX_CLOUD_", "GRAFANA_CLOUD_"))})
    return values


def require(env: dict[str, str], *keys: str) -> list[str]:
    missing = [k for k in keys if not env.get(k)]
    if missing:
        raise SystemExit(f"Missing in {ENV_FILE.name}: {', '.join(missing)} (see .env.cloud.example)")
    return [env[k] for k in keys]


class HttpError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status = status


def request(method: str, url: str, token_header: str, body=None, content_type: str = "application/json",
            extra_headers: dict[str, str] | None = None):
    """Send a request; return parsed JSON (or text) and raise HttpError on 4xx/5xx."""
    data = None
    if body is not None:
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    headers = {"Authorization": token_header, "Accept": "application/json", "Content-Type": content_type}
    headers.update(extra_headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode(errors="replace")) from None
    try:
        return json.loads(text) if text else None
    except json.JSONDecodeError:
        return text
