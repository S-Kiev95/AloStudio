"""The Guardian's report: masking, status and backups (Vigilante, etapa 3a)."""

from __future__ import annotations

from datetime import datetime

from app.domains.guardian.assess import assess
from app.domains.guardian.collect import mask, read_backups
from app.domains.guardian.service import plain_summary


def _facts(**prom_overrides: object) -> dict[str, object]:
    prom: dict[str, object] = {
        "app": {"http://x/health": {"always_up": True, "uptime_pct": 100, "down_minutes": 0}},
        "postgres_always_up": True,
        "redis_always_up": True,
        "targets_down_now": [],
        "disk_pct": 40.0,
        "mem_available_min_pct": 30.0,
        "cpu_max_pct": 50.0,
        "queue_max": 0.0,
        "cert_days": 60.0,
    }
    prom.update(prom_overrides)
    loki = {"http_5xx": 0, "tracebacks": {}, "ssh_failed": 0}
    return {"unavailable": [], "prometheus": prom, "loki": loki, "backups": {"configured": False}}


def test_mask_hides_personal_data_and_secrets() -> None:
    line = (
        "2026-12-10 10:00:01 ERROR send failed to ana.perez@example.com +598 99 123 456 "
        "token=EAAGabcdefghijklmnopqrstuvwxyz0123 from 10.1.2.3 id 42"
    )
    out = mask(line)

    assert "ana.perez" not in out and "<correo>" in out
    assert "99 123 456" not in out
    assert "EAAG" not in out
    assert "10.1.2.3" not in out
    assert not out.startswith("2026")
    assert mask("retry 1 of 3") == mask("retry 2 of 3")


def test_all_fine_is_ok() -> None:
    status, findings = assess(_facts())

    assert status == "ok"
    assert findings == []
    assert plain_summary(status, findings).startswith("Todo bien")


def test_a_short_blink_is_worth_a_look_and_an_outage_is_a_problem() -> None:
    blink = {"http://x/health": {"always_up": False, "uptime_pct": 99.9, "down_minutes": 2}}
    outage = {"http://x/health": {"always_up": False, "uptime_pct": 97.0, "down_minutes": 40}}

    assert assess(_facts(app=blink))[0] == "watch"
    status, findings = assess(_facts(app=outage))
    assert status == "problem"
    assert "40 min" in findings[0]["text"]


def test_alert_thresholds_and_worst_first() -> None:
    status, findings = assess(_facts(disk_pct=85.0, mem_available_min_pct=15.0))

    assert status == "problem"
    assert [f["level"] for f in findings] == ["problem", "watch"]


def test_a_source_that_could_not_be_read_is_reported() -> None:
    facts = {"unavailable": ["loki: ConnectError"], "backups": {"configured": False}}

    status, findings = assess(facts)

    assert status == "watch"
    assert "loki" in findings[0]["text"]


def test_backups_from_the_script_log(tmp_path) -> None:
    log = tmp_path / "respaldo.log"
    log.write_text(
        "2026-12-09 03:30:00 empieza (ctc)\n"
        "2026-12-09 03:41:00 termina bien\n"
        "2026-12-10 03:30:00 empieza (ctc)\n"
        "2026-12-10 03:35:00 FALLA: restic: repository locked\n",
        encoding="utf-8",
    )
    now = datetime(2026, 12, 10, 12, 0)

    backups = read_backups(str(log), now)

    assert backups["failed_after_last_ok"] is True
    assert backups["hours_since_ok"] == 32.3
    status, findings = assess({"unavailable": [], "backups": backups})
    assert status == "problem"
    # The failure, the 32 h without a good one, and no restore test yet.
    assert len(findings) == 3
    assert read_backups("", now) == {"configured": False}
    assert read_backups(str(tmp_path / "missing.log"), now)["readable"] is False


def test_the_monthly_restore_test_is_read_apart(tmp_path) -> None:
    log = tmp_path / "respaldo.log"
    log.write_text(
        "2026-11-01 05:00:00 prueba: empieza (staging)\n"
        "2026-11-01 05:02:00 prueba: termina bien\n"
        "2026-12-01 05:00:00 prueba: empieza (staging)\n"
        "2026-12-01 05:01:00 prueba: FALLA: 2 conteos no coinciden\n"
        "2026-12-10 03:31:00 termina bien\n",
        encoding="utf-8",
    )

    backups = read_backups(str(log), datetime(2026, 12, 10, 12, 0))

    test = backups["restore_test"]
    assert test["failed_after_last_ok"] is True
    assert test["days_since_ok"] > 35
    # A test line is not a backup: the backup itself is fine.
    assert backups["failed_after_last_ok"] is False
    assert backups["hours_since_ok"] < 9
    status, findings = assess({"unavailable": [], "backups": backups})
    assert status == "problem"
    texts = [f["text"] for f in findings]
    assert "La última prueba de restauración falló." in texts
    assert any("hace 39 días" in t for t in texts)


def test_backup_times_are_the_servers_local_time(tmp_path) -> None:
    """The script writes local time; the report runs in UTC."""
    from datetime import UTC

    log = tmp_path / "respaldo.log"
    just_now = datetime.now().replace(microsecond=0)  # local, like the script
    log.write_text(f"{just_now:%Y-%m-%d %H:%M:%S} termina bien\n", encoding="utf-8")

    backups = read_backups(str(log), datetime.now(UTC))

    assert 0 <= backups["hours_since_ok"] < 0.1


async def test_the_report_goes_to_telegram_only_when_configured(monkeypatch) -> None:
    import httpx
    import respx

    from app.core.config import get_settings
    from app.domains.guardian.models import GuardianReport
    from app.domains.guardian.service import send_to_telegram

    report = GuardianReport(status="watch", summary="Un corte de 2 min.")
    settings = get_settings()
    monkeypatch.setattr(settings, "guardian_telegram_bot_token", "")
    assert await send_to_telegram(report) is False

    monkeypatch.setattr(settings, "guardian_telegram_bot_token", "123:abc")
    monkeypatch.setattr(settings, "guardian_telegram_chat_id", "42")
    with respx.mock:
        route = respx.post("https://api.telegram.org/bot123:abc/sendMessage").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        assert await send_to_telegram(report) is True
    body = route.calls[0].request.read().decode()
    assert '"chat_id":"42"' in body.replace(" ", "")
    assert "Para mirar" in body and "Un corte de 2 min." in body
