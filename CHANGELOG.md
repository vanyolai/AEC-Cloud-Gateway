# Changelog

## 0.5.4 — 2026-12-28
- An idle battery is published as `battery_power_w` 0 when batWorkMode gives no
  direction but the reported battery power or current is zero. Previously the
  value was null, so consumers that skip null (MyHome) kept showing the last
  charge or discharge value. `battery_direction` stays null, and a nonzero
  value with an unknown mode still gives null signed power.

## 0.5.3 — 2026-12-22
- Battery charging is recognised: batWorkMode 1 gives `battery_direction`
  "charging" and a negative `battery_power_w` (positive = discharge, negative =
  charge). Verified live on 2026-12-22: PV 2576 W, load 387 W, reported
  battery power 2165 W (unsigned) with mode 1. Previously the signed value was
  null while charging, so MyHome received no battery power samples.
- Unknown modes (e.g. 0) still give null signed power; the reported value and
  mode remain available. The discharge runtime estimate is unchanged.

## 0.5.2 — 2026-12-20
- Automatic, backed-off resumption after recoverable cloud failures: a
  SessionExpiredError (session rejected right after a successful re-login) or
  an exhausted rate-limit budget no longer halts polling until restart. The
  first retry follows after 15 minutes, then 30, 60 minutes and so on, capped at
  3 hours (`AEC_RECOVERY_INITIAL_SECONDS`, `AEC_RECOVERY_MAX_SECONDS`,
  `AEC_RECOVERY_ENABLED`). Live incident 2026-12-17: a network timeout was
  followed by a SessionExpiredError and polling stayed halted for three days.
- A rejected login (wrong credentials, missing session cookie) still stops
  polling until restart, also during an automatic retry, to avoid account
  lockout.
- New `recovery` object in diagnostics: state (running/waiting/probing/stopped),
  reason, attempts, next attempt time and countdown, recoveries.
  `polling_halted` remains true while waiting for the next retry.

## 0.5.1
- Optional configured nominal battery capacity and cutoff SOC, derived energy and conditional discharge runtime, time-weighted rolling power with coverage and gap guards.
- Seven additive summary fields and HA sensors when configured; original API values preserved.
- Cutoff is not available in verified API responses; no invented cutoff and no settings writes. CI and Docker succeeded; live validation pending.

## 0.5.0 — 2026-11-27
- Optional Home Assistant MQTT discovery: 50 sensors, stable installation IDs,
  retained config, dual availability, expiration and explicit removal mode.
- Bounded independent discovery retries and diagnostic progress.
- Developer handover and deployment/test documentation.
- Existing MQTT and PostgreSQL contracts unchanged. Basic live HA discovery,
  representative sensor values and unknown-value handling verified; remaining
  lifecycle and energy statistics tests pending.

## 0.4.2 — 2026-11-27
- Session rejection reason and endpoint, cookie metadata/presence/rotation,
  observed session ages; no secret values.
- Independent MQTT and log heartbeat intervals.
- CI and Docker build succeeded; live session renewal observed.

## 0.4.1 — 2026-11-27
- Runtime diagnostics, output counts, safe transport errors and MQTT heartbeat.
- Live collection verified. CI for this commit failed; subsequent v0.4.2 CI passed.

## 0.4.0 — 2026-11-26
- Optional PostgreSQL storage, transactional schema v1 and retention.
- Independent optional MQTT and database outputs; no durable spool.
- CI/Docker and overnight live collection verified.

## 0.3.0 — 2026-11-26
- Read-only Docker MQTT daemon, separate schedules, retained state and availability.

## 0.2.0 — 2026-11-26
- Device discovery and normalized snapshots; null/zero preservation.

## 0.1.1 — 2026-11-26
- Interactive smoke test and private capture/replay workflow.

## 0.1.0 — 2026-11-26
- Standalone Python client, synthetic fixtures, retry and session renewal, CI.
