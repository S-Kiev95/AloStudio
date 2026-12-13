"""What the Guardian reads from the server (PLAN.vigilante.md, etapa 3a).

Read-only HTTP queries to the observability stack on the same host
(Prometheus and Loki listen on 127.0.0.1) and, when the server has one, the
backup script's log. Each source fails on its own: what could not be read is
listed in ``unavailable`` and the rest of the report still goes out.

The queries are the ones behind the 11 alerts of etapa 1
(``ops/observabilidad/grafana/provisioning/alerting``), over the report's
window instead of the last minutes.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Coroutine
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings

TIMEOUT = httpx.Timeout(20.0, connect=5.0)
TOP_ERRORS = 8
ERROR_LINES_LIMIT = 2000
ERROR_TEXT_MAX = 220

_PROM = {
    "app_up_min": 'min by (instance) (min_over_time(probe_success{job="alostudio"}[{w}]))',
    "app_up_avg": 'avg by (instance) (avg_over_time(probe_success{job="alostudio"}[{w}]))',
    "postgres_up_min": "min(min_over_time(pg_up[{w}]))",
    "redis_up_min": "min(min_over_time(redis_up[{w}]))",
    "targets_down": "up == 0",
    "disk_pct": (
        '100 * (1 - node_filesystem_avail_bytes{mountpoint="/"}'
        ' / node_filesystem_size_bytes{mountpoint="/"})'
    ),
    "mem_available_min_pct": (
        "min_over_time((100 * node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)[{w}:5m])"
    ),
    "cpu_avg_pct": '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[{w}])))',
    "cpu_max_pct": (
        'max_over_time((100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))))[{w}:5m])'
    ),
    "queue_max": 'max_over_time(max(redis_key_size{key="arq:queue"})[{w}:5m])',
    "cert_days": '(min(probe_ssl_earliest_cert_expiry{parte="publico"}) - time()) / 86400',
}

# Access-log lines of answered requests are not errors, even when the URL
# carries ``error=`` (a cancelled OAuth login, for one).
_NOT_ACCESS_OK = '!~ "HTTP/1\\\\.1\\" [1-4]\\\\d\\\\d"'

_LOKI = {
    "http_5xx": (
        'sum(count_over_time({job="alostudio", servicio="backend"}'
        ' |~ "HTTP/1\\\\.1\\" 5\\\\d\\\\d" [{w}]))'
    ),
    "tracebacks": 'sum by (servicio) (count_over_time({job="alostudio"} |= "Traceback" [{w}]))',
    "error_lines": (
        'sum by (servicio) (count_over_time({job="alostudio", servicio=~"backend|worker|panel"}'
        f" {_NOT_ACCESS_OK}"
        ' |~ "(?i)\\\\b(error|exception|critical)\\\\b" [{w}]))'
    ),
    "ssh_failed": (
        'sum(count_over_time({servicio="ssh"} |~ "Failed password|Invalid user" [{w}]))'
    ),
    "fail2ban_bans": 'sum(count_over_time({servicio="fail2ban"} |= " Ban " [{w}]))',
}

_ERROR_LOG_QUERY = (
    '{job="alostudio", servicio=~"backend|worker|panel"}'
    f" {_NOT_ACCESS_OK}"
    ' |~ "(?i)\\\\b(error|exception|critical|traceback)\\\\b"'
)

# What is masked before an error line is kept or sent to the model: the
# Guardian reads the server, never a customer.
_MASKS = (
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "<correo>"),
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<id>"),
    (
        re.compile(
            r"(?i)\b(token|key|secret|password|pass|authorization|bearer|dsn)\b"
            r"(\s*[=:]\s*|\s+)\S+"
        ),
        r"\1=<oculto>",
    ),
    (re.compile(r"\b[A-Za-z0-9_\-]{24,}\b"), "<clave>"),
    (re.compile(r"\+?\d[\d\s-]{5,}\d"), "<número>"),
    (re.compile(r"\d+"), "N"),
)
_TIMESTAMP = re.compile(r"^\S*\d{4}-\d{2}-\d{2}[T ][\d:.,]+\S*\s*")


def mask(text: str) -> str:
    """A log line with personal data, secrets and changing numbers taken
    out, so repeats of the same error look the same."""
    out = _TIMESTAMP.sub("", text.strip())
    for pattern, repl in _MASKS:
        out = pattern.sub(repl, out)
    out = re.sub(r"\s+", " ", out).strip()
    return out[:ERROR_TEXT_MAX]


def _window(hours: int) -> str:
    return f"{hours}h"


def _number(value: Any) -> float | None:
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


async def _prom(client: httpx.AsyncClient, base: str, query: str) -> list[dict[str, Any]]:
    resp = await client.get(f"{base.rstrip('/')}/api/v1/query", params={"query": query})
    resp.raise_for_status()
    return list(resp.json()["data"]["result"])


async def _loki(client: httpx.AsyncClient, base: str, query: str) -> list[dict[str, Any]]:
    resp = await client.get(f"{base.rstrip('/')}/loki/api/v1/query", params={"query": query})
    resp.raise_for_status()
    return list(resp.json()["data"]["result"])


def _single(result: list[dict[str, Any]]) -> float | None:
    return _number(result[0]["value"][1]) if result else None


def _by_label(result: list[dict[str, Any]], label: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in result:
        value = _number(row["value"][1])
        if value is not None:
            out[str(row["metric"].get(label, "?"))] = value
    return out


async def read_prometheus(client: httpx.AsyncClient, base: str, hours: int) -> dict[str, Any]:
    w = _window(hours)
    q = {k: v.replace("{w}", w) for k, v in _PROM.items()}
    app_min = _by_label(await _prom(client, base, q["app_up_min"]), "instance")
    app_avg = _by_label(await _prom(client, base, q["app_up_avg"]), "instance")
    down = await _prom(client, base, q["targets_down"])
    return {
        "app": {
            inst: {
                "always_up": app_min.get(inst) == 1,
                "uptime_pct": round(100 * avg, 3),
                "down_minutes": round((1 - avg) * hours * 60),
            }
            for inst, avg in app_avg.items()
        },
        "postgres_always_up": _single(await _prom(client, base, q["postgres_up_min"])) == 1,
        "redis_always_up": _single(await _prom(client, base, q["redis_up_min"])) == 1,
        "targets_down_now": sorted(
            f"{r['metric'].get('job', '?')} {r['metric'].get('instance', '')}".strip() for r in down
        ),
        "disk_pct": _single(await _prom(client, base, q["disk_pct"])),
        "mem_available_min_pct": _single(await _prom(client, base, q["mem_available_min_pct"])),
        "cpu_avg_pct": _single(await _prom(client, base, q["cpu_avg_pct"])),
        "cpu_max_pct": _single(await _prom(client, base, q["cpu_max_pct"])),
        "queue_max": _single(await _prom(client, base, q["queue_max"])),
        "cert_days": _single(await _prom(client, base, q["cert_days"])),
    }


async def read_loki(
    client: httpx.AsyncClient, base: str, hours: int, end: datetime
) -> dict[str, Any]:
    w = _window(hours)
    q = {k: v.replace("{w}", w) for k, v in _LOKI.items()}
    return {
        "http_5xx": _single(await _loki(client, base, q["http_5xx"])) or 0,
        "tracebacks": _by_label(await _loki(client, base, q["tracebacks"]), "servicio"),
        "error_lines": _by_label(await _loki(client, base, q["error_lines"]), "servicio"),
        "ssh_failed": _single(await _loki(client, base, q["ssh_failed"])) or 0,
        "fail2ban_bans": _single(await _loki(client, base, q["fail2ban_bans"])) or 0,
        "top_errors": await _top_errors(client, base, hours, end),
    }


async def _top_errors(
    client: httpx.AsyncClient, base: str, hours: int, end: datetime
) -> list[dict[str, Any]]:
    end_ns = int(end.timestamp() * 1e9)
    resp = await client.get(
        f"{base.rstrip('/')}/loki/api/v1/query_range",
        params={
            "query": _ERROR_LOG_QUERY,
            "start": str(end_ns - hours * 3600 * 10**9),
            "end": str(end_ns),
            "limit": str(ERROR_LINES_LIMIT),
            "direction": "backward",
        },
    )
    resp.raise_for_status()
    counts: Counter[tuple[str, str]] = Counter()
    for stream in resp.json()["data"]["result"]:
        service = str(stream.get("stream", {}).get("servicio", "?"))
        for _ts, line in stream.get("values", []):
            text = mask(line)
            if text:
                counts[(service, text)] += 1
    return [
        {"service": service, "text": text, "count": n}
        for (service, text), n in counts.most_common(TOP_ERRORS)
    ]


def read_backups(path: str, now: datetime) -> dict[str, Any]:
    """The last run of ``ops/respaldo/respaldar.sh`` from its log, whose
    lines are ``YYYY-MM-DD HH:MM:SS message``, and of the monthly restore
    test (``probar-restauracion.sh``), whose messages start with ``prueba:``."""
    if not path:
        return {"configured": False}
    log = Path(path).expanduser()
    if not log.is_file():
        return {"configured": True, "readable": False}
    last_ok = last_fail = test_ok = test_fail = None
    last_fail_text = test_fail_text = ""
    # About 60 days of daily backups: the monthly test stays in sight.
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-2000:]:
        stamp, _, message = line[:19], line[19:20], line[20:].strip()
        try:
            # The script writes the server's local time.
            when = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").astimezone(UTC)
        except ValueError:
            continue
        if message.startswith("prueba: "):
            test = message.removeprefix("prueba: ")
            if test.startswith("FALLA"):
                test_fail, test_fail_text = when, mask(test)
            elif test.startswith("termina bien"):
                test_ok = when
        elif message.startswith("FALLA"):
            last_fail, last_fail_text = when, mask(message)
        elif message.startswith("termina bien"):
            last_ok = when
    now_utc = now.astimezone(UTC)
    days_since_test = round((now_utc - test_ok).total_seconds() / 86400, 1) if test_ok else None
    hours_since_ok = (
        round((now.astimezone(UTC) - last_ok).total_seconds() / 3600, 1) if last_ok else None
    )
    return {
        "configured": True,
        "readable": True,
        "last_ok": last_ok.isoformat() if last_ok else None,
        "hours_since_ok": hours_since_ok,
        "last_fail": last_fail.isoformat() if last_fail else None,
        "last_fail_text": last_fail_text,
        "failed_after_last_ok": bool(last_fail and (not last_ok or last_fail > last_ok)),
        "restore_test": {
            "last_ok": test_ok.isoformat() if test_ok else None,
            "days_since_ok": days_since_test,
            "last_fail_text": test_fail_text,
            "failed_after_last_ok": bool(test_fail and (not test_ok or test_fail > test_ok)),
        },
    }


async def collect(end: datetime, hours: int = 24) -> dict[str, Any]:
    """Everything the report needs; never raises for a source that is down."""
    settings = get_settings()
    facts: dict[str, Any] = {"window_hours": hours, "unavailable": []}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        sources: dict[str, Coroutine[Any, Any, dict[str, Any]]] = {
            "prometheus": read_prometheus(client, settings.guardian_prometheus_url, hours),
            "loki": read_loki(client, settings.guardian_loki_url, hours, end),
        }
        for name, reading in sources.items():
            try:
                facts[name] = await reading
            except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
                facts["unavailable"].append(f"{name}: {type(exc).__name__}")
    try:
        facts["backups"] = read_backups(settings.guardian_backup_log, end)
    except OSError as exc:
        facts["unavailable"].append(f"respaldos: {type(exc).__name__}")
    return facts


__all__ = ["collect", "mask", "read_backups"]
