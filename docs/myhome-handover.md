# AEC → MyHome — integration handover (2026-12-05)

This is the resume point for the MyHome development conversation. The objective
is to display AEC solar production as a separate inverter data stream alongside
the A1 and H meters in one MyHome energy UI, using Vanyo Portal as a functional
reference. Keep the standalone AEC publisher and working Home Assistant setup.
No new AEC dashboard, control writes, network policy changes or polling changes
are needed for the first integration.

## Repositories and verified state at handover

- [AEC Cloud Gateway](https://github.com/vanyolai/AEC-Cloud-Gateway):
  main at `f4e8a118cb3d62922f436bebe9b66be38d4c2606` (LAN investigation
  documentation). v0.5.1 implementation `d9dadf23a0a77bb1c6b60adbefadbc91d751f98a`,
  green CI and Docker runs 46262520991 and 46262520976. v0.5.0 was confirmed
  live on 2026-11-27: summary/detail MQTT and PostgreSQL delivery, HA discovery
  and representative HA readings. v0.5.1 live deployment/estimates are not
  confirmed; check actual running image/version and diagnostics.
- [MyHome MQTT Gateway PR #1](https://github.com/vanyolai/myhome-mqtt-gateway/pull/1):
  MQTT receiver and 51-field AEC profile, feature/mqtt-receiver at
  `4a0ccd90c5658ebe3bf5e744b58f1b5fa5afd4ba`.
- [MyHome MQTT Gateway PR #2](https://github.com/vanyolai/myhome-mqtt-gateway/pull/2):
  feature/myhome-aec-energy-sink at `9cc821897a0fc647b2a27168c0daac99c1e90910`.
  Builds on PR #1; both open, default main still README only. Python 3.11
  and 3.13 offline CI green; PR reports 16 local tests and Ruff passing.
  No live AEC → MyHome delivery verified. Review current HEAD/PR dependency
  and merge order, not the old receiver-only main.
- [MyHome PR #88](https://github.com/vanyolai/myhome/pull/88):
  feature/energy-dashboard-detail-and-portal-billing at
  `304a1120d756254e0e775a719f4d81986211af93`, open/unmerged at handover.
  Adds the Vanyo Portal-inspired energy views, inverter PV/battery/grid
  display and A1/H meter UI. PR reports 550 PHPUnit tests, 24 JS tests and
  responsive Chromium checks; GitHub checks include pending/running jobs,
  so do not claim all CI green. Confirm actual deployed MyHome revision
  and related energy API capability before upgrading. MyHome #85/#86 were
  previously reported merged; deployment of those changes also needs
  confirmation.
- [MyHome Device API](https://github.com/vanyolai/myhome/blob/main/docs/CLIENT_DEVICE_API.md);
  check latest contract and energy metric definitions before modifying code.

## Data path and semantics

AEC inverter → AEC cloud HTTPS → AEC Cloud Gateway → existing Mosquitto
→ MyHome MQTT Gateway → MyHome HTTPS Device API → MyHome energy UI.
PostgreSQL and Home Assistant remain independent consumers/outputs.
MyHome must not start a second AEC cloud poller.

Default prefix `aec/inverter`; confirm the actual configured prefix. QoS 1,
retained topics:

| Topic | Payload |
|---|---|
| aec/inverter/availability | online/offline (gateway LWT) |
| aec/inverter/summary/state | schema=1 flat JSON, UTC fetched_at, 60 s default |
| aec/inverter/summary/availability | online/offline |
| aec/inverter/detail/state | schema=1 flat JSON, UTC fetched_at, 300 s default |
| aec/inverter/detail/availability | online/offline |
| aec/inverter/diagnostics | health JSON, reported_at, version (optional monitoring) |

Require gateway + relevant source online and fresh state (receiver example
180/900 s max ages). Retained data is not necessarily fresh. fetched_at is
local cloud fetch time, not proven device measurement time. Summary/detail
are independently sampled. Null or missing values are unknown: never zero;
actual numeric zero is valid. Preserve original counters and units.
Signed battery power: positive discharge, negative charge by contract, but
only discharge mode -1 verified. Unverified directions give null signed
power. Grid sign unverified; use A1/H authoritative meter registers for their
own energy/billing, not inferred signed inverter fields. No PV duplication in
meter imports.

## MVP already implemented in PR #2

| AEC summary/state field | MyHome canonical channel | Unit |
|---|---|---|
| pv_power_w | pv_power | W |
| pv_energy_total_kwh | pv_energy_total | kWh |

The sink actually sends **only these two metrics**; battery/grid display
support on the MyHome side is not proof of their forwarding. The receiver
profile has 30 summary and 21 detail fields; the seven optional v0.5.1
estimate fields are not in that profile yet. Do not add extra metrics to
the live MVP before confirming semantics and current MyHome API support.

The sink uses inventory protocol 2, PUT /api/v1/devices/inventory, point key
`aec.<configured-device-key>` (kind inverter), POST
/api/v1/devices/telemetry/channels, Bearer token, location ULID and the shared
energy system_key for the location. Each AEC data source must be separate from
A1/H sources: inventory is a full snapshot for that supplier, so reuse of an
existing meter token could retire its inventory. Request only necessary read-only
telemetry/inventory permissions. Example configuration (placeholders only;
real settings stay private):

```toml
[brokers.local]
host = "mosquitto"
port = 8883
tls = true
protocol = "3.1.1"
client_id = "myhome-aec-receiver"
username = "myhome-receiver"
password_env = "MQTT_PASSWORD"

[devices.inverter_a]
broker = "local"
profile = "aec"
prefix = "aec/inverter"
max_age = { summary = 180, detail = 900 }

[myhome]
base_url = "https://myhome.example"
location = "REPLACE_WITH_LOCATION_ULID"
inventory_revision = 1
system_key = "REPLACE_WITH_EXISTING_A1_H_SYSTEM_KEY"
system_name = "Otthoni energiarendszer"
spool_path = "myhome-aec.sqlite"
```

Use actual broker port/TLS/CA, not these assumed example values. Unique client
ID, dedicated MQTT subscriber read ACL for five state/availability topics,
MYHOME_TOKEN and MQTT_PASSWORD from private environment. Keep device key stable
(e.g. inverter_a), system key exactly the same as existing A1/H meter inventory,
inventory revision monotonic per supplier when inventory changes. Do not
confuse location ULID with its name. Persistent writable SQLite spool (WAL)
stores stable event/batch IDs and waits for active channel admission. Code
currently sends one record per request, 47h59m expiry, 5-minute inventory sync,
validates HTTP 202 acknowledgement including skipped/duplicates. This is not
a guarantee of lossless MQTT delivery, a manifest/diagnostics implementation,
or historical import. Review broker/session and ACK behavior, bounded spool
and expiry logs as needed. Receiver-only mode still emits JSONL.

## Deployment and acceptance (next conversation)

1. Recheck GitHub PRs, checks, dependencies and running versions. Resolve the
   stacked receiver/sink PRs and energy dashboard PR in their own projects;
   do not restart development based on obsolete README. Run current tests
   and review the Device API contract. No production merge/release was made
   for this handover.
2. Confirm AEC MQTT live with a restricted reader: fresh summary, valid
   availability and both PV fields, real zero at night, accumulated kWh
   register, expected topic prefix. Check diagnostics version. PostgreSQL
   `aec_snapshots` is optional independent JSONB history; no schema change.
3. On MyHome, create a dedicated AEC supplier/source attached to the existing
   location, use its site ULID and the **same** energy system_key as A1/H.
   Generate a suitable token privately; verify inventory approval/active PV
   channels without modifying meter sources.
4. Package and deploy the MQTT gateway on Proteus using existing Dockge
   conventions (external cloud network, existing mosquitto, UID/GID 1000:1000,
   env_file .env, writable persistent spool, no inbound ports). Stack convention
   /mnt/applications/stacks/<app>, runtime appdata/<app>, large data data/<app>.
   PR #2 tree has no Dockerfile, Compose or GHCR pipeline yet: build/release
   packaging is still needed if no newer branch exists. Do not assume this
   is the separate Modbus gateway running on a Raspberry Pi.
5. Verify inventory → approved/active channels → actual HTTP 202 storage →
   MyHome inverter selection and Overview/Energy PV values, chart after
   sampling, A1/H meters unchanged. Compare fresh MQTT, gateway spool/ACK
   and MyHome persisted values; numeric zero/night and unknown/stale/offline
   handling; restart/reconnect and duplicate recovery; no duplicate meters,
   no invalid synthetic history. Preserve HA and AEC PostgreSQL writes.
   Confirm MyHome UI has appropriate PV cumulative register delta handling.
6. Extend battery display only after MVP live validation; independent follow-up
   for historical import/backfill. Update all relevant docs, changelogs and
   tests with verified versus pending evidence.

## Battery, missing data and deferred work

User bank: 2 × 16 kWh LiFePO4, nominal 32 kWh. API SOC verified (example 24%);
vendor capacity and remaining-energy values null. Optional v0.5.1 fields
are additive; do not substitute them for measured values. Configure nominal
capacity 32 for this installation and leave cutoff empty until actual
operating-mode cutoff verified. Default averaging window 1800 s; requires
80% consecutive valid discharge coverage, resets on interruption/restart and
gaps; use battery-side net power, not household load. Unknown cutoff means
usable energy and ETA unknown. See [battery-estimates.md](battery-estimates.md)
for seven exact field keys and math. Estimate feature not verified live.
No control/settings writes; ETA informational only.

Vendor HA package investigated (cloud corroborates current polling; local
mDNS/TCP candidate not reachable in tested LAN, targeted ports closed, extended
scan stopped). Do not reopen ports/scan or bypass network isolation for this
MVP. Vendor developer Cloud MQTT/Cloud API require additional credentials,
not configured. Historical chartMap and backfill need timestamp/sign/DST
validation; stored snapshot fetched_at is not historic measurement time.
Do not replay old samples through live API bypassing freshness/admission.
See [development.md](development.md), [gateway.md](gateway.md),
[telemetry.md](telemetry.md), [vendor-ha-review.md](vendor-ha-review.md).

No credentials, real identifiers, private logs or captures are included.
