"""How the server did, worked out from the facts without AI.

The thresholds are the alerts' of etapa 1, so the report and Grafana agree:
an alert threshold crossed during the window is a problem, being close to it
is worth a look.
"""

from __future__ import annotations

from typing import Any

from app.domains.guardian.models import STATUS_OK, STATUS_PROBLEM, STATUS_WATCH

_RANK = {STATUS_OK: 0, STATUS_WATCH: 1, STATUS_PROBLEM: 2}


def _add(findings: list[dict[str, str]], level: str, text: str) -> None:
    findings.append({"level": level, "text": text})


def _servers(prom: dict[str, Any], findings: list[dict[str, str]]) -> None:
    for instance, app in sorted((prom.get("app") or {}).items()):
        if app.get("always_up"):
            continue
        minutes = app.get("down_minutes") or 0
        # A restart blinks the probe for a minute or two: worth a look, not
        # an outage.
        level = STATUS_PROBLEM if minutes >= 5 else STATUS_WATCH
        _add(
            findings,
            level,
            f"AloStudio no respondió unos {max(minutes, 1)} min en {instance}.",
        )
    if prom.get("postgres_always_up") is False:
        _add(findings, STATUS_PROBLEM, "Postgres dejó de responder en algún momento.")
    if prom.get("redis_always_up") is False:
        _add(findings, STATUS_PROBLEM, "Redis dejó de responder en algún momento.")
    for target in prom.get("targets_down_now") or []:
        _add(findings, STATUS_PROBLEM, f"Ahora no responde: {target}.")


def _resources(prom: dict[str, Any], findings: list[dict[str, str]]) -> None:
    disk = prom.get("disk_pct")
    if disk is not None and disk > 80:
        _add(findings, STATUS_PROBLEM, f"Disco al {disk:.0f} %.")
    elif disk is not None and disk > 70:
        _add(findings, STATUS_WATCH, f"Disco al {disk:.0f} %.")
    mem = prom.get("mem_available_min_pct")
    if mem is not None and mem < 10:
        _add(findings, STATUS_PROBLEM, f"La memoria libre bajó a {mem:.0f} %.")
    elif mem is not None and mem < 20:
        _add(findings, STATUS_WATCH, f"La memoria libre bajó a {mem:.0f} %.")
    cpu = prom.get("cpu_max_pct")
    if cpu is not None and cpu > 90:
        _add(findings, STATUS_WATCH, f"El procesador llegó al {cpu:.0f} %.")
    queue = prom.get("queue_max")
    if queue is not None and queue > 100:
        _add(findings, STATUS_PROBLEM, f"La cola de tareas llegó a {queue:.0f}.")
    elif queue is not None and queue > 50:
        _add(findings, STATUS_WATCH, f"La cola de tareas llegó a {queue:.0f}.")
    cert = prom.get("cert_days")
    if cert is not None and cert < 14:
        _add(findings, STATUS_PROBLEM, f"El certificado vence en {cert:.0f} días.")
    elif cert is not None and cert < 21:
        _add(findings, STATUS_WATCH, f"El certificado vence en {cert:.0f} días.")


def _errors(loki: dict[str, Any], findings: list[dict[str, str]]) -> None:
    http_5xx = loki.get("http_5xx") or 0
    if http_5xx > 20:
        _add(findings, STATUS_PROBLEM, f"{http_5xx:.0f} respuestas con error 5xx.")
    elif http_5xx > 0:
        _add(findings, STATUS_WATCH, f"{http_5xx:.0f} respuestas con error 5xx.")
    tracebacks = sum((loki.get("tracebacks") or {}).values())
    if tracebacks > 10:
        _add(findings, STATUS_PROBLEM, f"{tracebacks:.0f} errores sin manejar.")
    elif tracebacks > 0:
        _add(findings, STATUS_WATCH, f"{tracebacks:.0f} errores sin manejar.")
    ssh = loki.get("ssh_failed") or 0
    if ssh > 100:
        _add(findings, STATUS_WATCH, f"{ssh:.0f} intentos fallidos de entrar por SSH.")


# The restore test runs on the 1st of each month.
TEST_MAX_DAYS = 35


def _backups(backups: dict[str, Any], findings: list[dict[str, str]]) -> None:
    if not backups.get("configured"):
        return
    if not backups.get("readable"):
        _add(findings, STATUS_PROBLEM, "No se puede leer el registro de respaldos.")
        return
    if backups.get("failed_after_last_ok"):
        _add(findings, STATUS_PROBLEM, "El último respaldo falló.")
    hours = backups.get("hours_since_ok")
    if hours is None:
        _add(findings, STATUS_PROBLEM, "No hay ningún respaldo terminado en el registro.")
    elif hours > 26:
        _add(findings, STATUS_PROBLEM, f"El último respaldo bueno es de hace {hours:.0f} horas.")
    test = backups.get("restore_test") or {}
    if test.get("failed_after_last_ok"):
        _add(findings, STATUS_PROBLEM, "La última prueba de restauración falló.")
    days = test.get("days_since_ok")
    if days is None:
        _add(findings, STATUS_WATCH, "Todavía no hay ninguna prueba de restauración buena.")
    elif days > TEST_MAX_DAYS:
        _add(
            findings,
            STATUS_WATCH,
            f"La última prueba de restauración buena es de hace {days:.0f} días.",
        )


def assess(facts: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    """``(status, findings)``: the worst level found and why."""
    findings: list[dict[str, str]] = []
    for source in facts.get("unavailable") or []:
        _add(findings, STATUS_WATCH, f"No se pudo leer {source}.")
    if "prometheus" in facts:
        _servers(facts["prometheus"], findings)
        _resources(facts["prometheus"], findings)
    if "loki" in facts:
        _errors(facts["loki"], findings)
    _backups(facts.get("backups") or {}, findings)
    status = max((f["level"] for f in findings), key=_RANK.__getitem__, default=STATUS_OK)
    findings.sort(key=lambda f: -_RANK[f["level"]])
    return status, findings


__all__ = ["assess"]
