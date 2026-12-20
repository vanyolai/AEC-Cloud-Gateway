import dataclasses
import json
import logging
from datetime import datetime, timezone

import pytest

from aec_cloud_gateway import gateway
from aec_cloud_gateway.errors import (
    AuthenticationError, RateLimitError, SessionExpiredError, TransportError,
)
from aec_cloud_gateway.gateway import Config
from aec_cloud_gateway.recovery import Recovery, halts_polling, is_recoverable

WALL = datetime(2026, 12, 17, 2, 26, 40, tzinfo=timezone.utc)


def test_classification():
    assert is_recoverable(SessionExpiredError("x"))
    assert is_recoverable(RateLimitError("x"))
    assert not is_recoverable(AuthenticationError("AEC login rejected"))
    assert not is_recoverable(TransportError("x"))
    assert halts_polling(AuthenticationError("x")) and halts_polling(SessionExpiredError("x"))
    assert not halts_polling(TransportError("x"))


def test_backoff_doubles_to_cap_and_resets_on_success():
    r = Recovery(True, 900, 3600, wall_clock=lambda: WALL)
    delays = []
    for _ in range(5):
        assert r.suspend(SessionExpiredError("x"), 0.0) is False
        assert r.halted and r.state == "waiting"
        delays.append(r.due)
        assert not r.ready(r.due - 0.1) and r.ready(r.due)
        r.resume()
        assert r.state == "probing" and not r.halted
    assert delays == [900, 1800, 3600, 3600, 3600]
    assert r.succeeded() is True
    assert (r.state, r.attempts, r.recoveries, r.reason) == ("running", 0, 1, None)
    assert r.succeeded() is False
    r.suspend(SessionExpiredError("x"), 0.0)
    assert r.due == 900


def test_rejected_login_stops_permanently():
    r = Recovery(True, 900, 3600, wall_clock=lambda: WALL)
    r.suspend(SessionExpiredError("x"), 0.0)
    r.resume()
    assert r.suspend(AuthenticationError("AEC login rejected"), 10.0) is True
    assert r.state == "stopped" and r.halted and not r.ready(1e12)
    assert r.reason == "AuthenticationError"
    r.succeeded()
    assert r.state == "stopped"


def test_disabled_keeps_previous_behaviour():
    r = Recovery(False, 900, 3600)
    assert r.suspend(SessionExpiredError("x"), 0.0) is True
    assert r.state == "stopped"


def test_snapshot():
    r = Recovery(True, 900, 10800, wall_clock=lambda: WALL)
    assert r.snapshot(0)["state"] == "running"
    r.suspend(SessionExpiredError("x"), 100.0)
    snap = r.snapshot(400.0)
    assert snap["state"] == "waiting" and snap["reason"] == "SessionExpiredError"
    assert snap["next_attempt_in_seconds"] == 600.0
    assert snap["suspended_at"] == WALL.isoformat()
    assert snap["next_attempt_at"] == "2026-12-17T02:41:40+00:00"
    assert (snap["attempts"], snap["initial_delay_seconds"], snap["max_delay_seconds"]) == (0, 900, 10800)
    json.dumps(snap)


def base_env():
    return {"AEC_POLL_ENABLED": "true", "AEC_EMAIL": "test@example.invalid",
            "AEC_PASSWORD": "fake", "MQTT_HOST": "broker"}


def test_config_defaults_and_validation():
    cfg = Config.from_env(base_env())
    assert (cfg.recovery_enabled, cfg.recovery_initial, cfg.recovery_max) == (True, 900, 10800)
    env = base_env() | {"AEC_RECOVERY_INITIAL_SECONDS": "20000"}
    assert Config.from_env(env).recovery_max == 20000
    for key, value in (("AEC_RECOVERY_INITIAL_SECONDS", "60"), ("AEC_RECOVERY_ENABLED", "yes"),
                       ("AEC_RECOVERY_MAX_SECONDS", "600000000")):
        with pytest.raises(ValueError):
            Config.from_env(base_env() | {key: value})
    with pytest.raises(ValueError):
        Config.from_env(base_env() | {"AEC_RECOVERY_INITIAL_SECONDS": "3600",
                                      "AEC_RECOVERY_MAX_SECONDS": "1800"})


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now


class FakeStop:
    def __init__(self, clock, limit):
        self.clock, self.limit = clock, limit

    def is_set(self):
        return self.clock.now >= self.limit

    def wait(self, seconds):
        self.clock.now += seconds


class FakeClient:
    request_attempts = request_retries = successful_logins = session_renewals = 0
    _authenticated = False
    _session = type("S", (), {"cookies": []})()
    session_health = type("H", (), {"snapshot": staticmethod(lambda cookies, auth: {})})()

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def run_scenario(monkeypatch, outcomes, limit, **cfg):
    clock = Clock()
    monkeypatch.setattr(gateway.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(gateway, "discover", lambda client, plant: ["device"])
    monkeypatch.setattr(gateway, "select_inverter", lambda devices, sn: "device")
    calls = []

    def poll(client, device, source, tz):
        assert source == "summary"
        calls.append(clock.now)
        outcome = outcomes.pop(0) if outcomes else {"online": False}
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(gateway, "poll_source", poll)
    config = dataclasses.replace(Config.from_env(base_env()), mqtt_enabled=False,
                                 diagnostics_log_interval=0, summary_interval=60, **cfg)
    gateway.run(config, FakeStop(clock, limit), client_factory=FakeClient)
    return calls


def test_session_expiry_retries_with_backoff_and_recovers(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "aec-gateway")
    outcomes = [{"online": False}, SessionExpiredError("x"), SessionExpiredError("x"),
                SessionExpiredError("x"), {"online": False}]
    calls = run_scenario(monkeypatch, outcomes, 9000)
    gaps = [b - a for a, b in zip(calls, calls[1:])]
    assert gaps[0] >= 60
    # first retry after 15 min, then 30 min, then 60 min
    assert [round(g, -1) for g in gaps[1:4]] == [900, 1800, 3600]
    assert len(calls) > 5  # normal polling continued after recovery
    text = caplog.text
    assert "AEC polling paused: SessionExpiredError; automatic retry 1 in 900s" in text
    assert "AEC polling recovered after 3 automatic attempt(s)" in text
    assert "suspended until restart" not in text


def test_rejected_login_is_not_retried(monkeypatch, caplog):
    outcomes = [AuthenticationError("AEC login rejected")]
    calls = run_scenario(monkeypatch, outcomes, 2 * 86400)
    assert calls == [0.0]
    assert "AEC polling suspended until restart: AuthenticationError" in caplog.text


def test_login_rejected_during_recovery_stops(monkeypatch, caplog):
    outcomes = [SessionExpiredError("x"), AuthenticationError("AEC login rejected")]
    calls = run_scenario(monkeypatch, outcomes, 86400)
    assert len(calls) == 2 and round(calls[1] - calls[0], -1) == 900
    assert "suspended until restart: AuthenticationError" in caplog.text


def test_recovery_can_be_disabled(monkeypatch):
    calls = run_scenario(monkeypatch, [SessionExpiredError("x")], 86400, recovery_enabled=False)
    assert calls == [0.0]


def test_diagnostics_report_recovery(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "aec-gateway")
    clock = Clock()
    monkeypatch.setattr(gateway.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(gateway, "discover", lambda client, plant: ["device"])
    monkeypatch.setattr(gateway, "select_inverter", lambda devices, sn: "device")

    def poll(*args):
        raise SessionExpiredError("x")

    monkeypatch.setattr(gateway, "poll_source", poll)
    config = dataclasses.replace(Config.from_env(base_env()), mqtt_enabled=False,
                                 diagnostics_log_interval=300)
    gateway.run(config, FakeStop(clock, 400), client_factory=FakeClient)
    reports = [json.loads(r.getMessage().split("Diagnostics: ", 1)[1])
               for r in caplog.records if r.getMessage().startswith("Diagnostics: ")]
    last = reports[-1]
    assert last["polling_halted"] is True
    assert last["recovery"]["state"] == "waiting"
    assert last["recovery"]["reason"] == "SessionExpiredError"
    assert 0 < last["recovery"]["next_attempt_in_seconds"] <= 900
