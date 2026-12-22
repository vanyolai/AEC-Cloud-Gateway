# Optional battery energy and runtime estimates (v0.5.1)

This feature is informational and read-only, not a battery safety controller.
The observed API reports SOC but returns -- for battery energy/capacity.
Do not substitute placeholder detail zeros or assume the low SOC alarm is
a shutdown threshold. The actual cutoff must be confirmed in inverter/BMS
settings; grid transfer SOC and off-grid shutdown SOC can differ.

## Configuration

Set nominal energy in kWh, summed for the full battery bank. Example for
two 16 kWh packs:

    AEC_BATTERY_CAPACITY_KWH=32
    AEC_BATTERY_CUTOFF_SOC_PERCENT=
    AEC_BATTERY_ETA_WINDOW_SECONDS=1800

Set cutoff only after verifying the applicable operating-mode threshold.
An empty cutoff leaves usable energy and runtime unknown. Empty capacity
disables estimates entirely. Window range 600–86400 seconds, default 1800.
No additional API requests, database schema changes or control writes.

## Derived summary fields

| Field | Units | Meaning |
| --- | --- | --- |
| battery_nominal_capacity_kwh | kWh | Configured nominal energy |
| battery_estimated_remaining_kwh | kWh | nominal × SOC / 100 |
| battery_cutoff_soc_percent | % | Explicit configured threshold |
| battery_estimated_usable_kwh | kWh | nominal × max(0, SOC - cutoff) / 100 |
| battery_avg_discharge_power_w | W | Time-weighted recent known discharge |
| battery_estimated_runtime_h | h | usable × 1000 / average W |
| battery_estimate_coverage_percent | % | Valid consecutive discharge span / requested window |

Original battery_capacity_kwh and battery_remaining_kwh still represent
vendor values and stay null if absent. No conversion of missing values to
zero. Estimates are stored with the original summary in JSONB and published
on the existing summary/state topic. HA discovery adds seven sensors using
the same device identity; no new cumulative energy counters. No forecast
state class is assigned to estimated runtime or derived energy.

## Runtime validity

Use battery-side power, not AC load: this reflects net battery draw including
losses and solar contribution when captured by the inverter. Only verified
discharge mode (-1) is accepted. Integrate each previous power over the
following sample interval (zero-order hold) with monotonic local fetch times,
clip to the rolling window, require 80% coverage before averaging. At default
window this is 24 minutes of contiguous valid intervals. Unknown/charging
direction, invalid power, summary failure/offline, restart or gap larger
than 2.5 summary intervals resets the rolling history. Zero watts are valid
during verified discharge but runtime remains unknown at zero current power
or average below 1 W (unless cutoff already reached in discharge, then 0).
At or below cutoff usable energy is zero. Unknown SOC yields unknown energy
and runtime. Charging (mode 1, negative power) resets the rolling history like any non-discharge sample. Rolling history is
process-local; no PostgreSQL history preload yet, even when storage enabled.
Cloud readings may be cached and fetch time is not a proven sample timestamp.
Runtime assumes current average discharge continues and cutoff remains the
same. It is not a weather forecast or guaranteed time to shutdown. Effective
capacity, BMS SOC accuracy, age, temperature, cell imbalance and protection
limits may reduce real usable energy. Do not use for critical alarms alone.

## Validation

Check existing summary/state and DB JSONB, ensure original fields unchanged.
With nominal 32 kWh, SOC 24%, and illustrative cutoff 20%, remaining is
7.68 kWh and usable 1.28 kWh. At 500 W sustained average runtime is 2.56 h.
Check unknown cutoff, warmup, zero/unknown power, interruption, restart and
HA entity availability. Use a new release for future verified cutoff readout
or durable historical averaging. Do not issue settings writes.
