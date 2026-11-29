"""Optional nominal-energy and conditional discharge ETA; no device settings writes."""
from collections import deque
from dataclasses import dataclass
import math


ESTIMATE_FIELDS = {
    "battery_nominal_capacity_kwh": "kWh",
    "battery_estimated_remaining_kwh": "kWh",
    "battery_cutoff_soc_percent": "%",
    "battery_estimated_usable_kwh": "kWh",
    "battery_avg_discharge_power_w": "W",
    "battery_estimated_runtime_h": "h",
    "battery_estimate_coverage_percent": "%",
}


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


@dataclass(frozen=True)
class BatteryConfig:
    capacity_kwh: float
    cutoff_soc: float | None
    window_seconds: int = 1800

    @classmethod
    def from_env(cls, env):
        capacity = env.get("AEC_BATTERY_CAPACITY_KWH", "").strip()
        cutoff = env.get("AEC_BATTERY_CUTOFF_SOC_PERCENT", "").strip()
        if not capacity:
            if cutoff:
                raise ValueError("Battery cutoff requires AEC_BATTERY_CAPACITY_KWH")
            return None
        try:
            nominal = float(capacity)
            minimum = float(cutoff) if cutoff else None
            window = int(env.get("AEC_BATTERY_ETA_WINDOW_SECONDS", "1800"))
        except ValueError:
            raise ValueError("Invalid battery estimation configuration") from None
        if not math.isfinite(nominal) or not 0 < nominal <= 1000000:
            raise ValueError("AEC_BATTERY_CAPACITY_KWH out of range")
        if minimum is not None and (not math.isfinite(minimum) or not 0 <= minimum < 100):
            raise ValueError("AEC_BATTERY_CUTOFF_SOC_PERCENT out of range")
        if not 600 <= window <= 86400:
            raise ValueError("AEC_BATTERY_ETA_WINDOW_SECONDS out of range")
        return cls(nominal, minimum, window)


class BatteryEstimator:
    """Time-weighted mean of consecutive known discharge readings.

    Integrate previous sample over the following interval (zero-order hold);
    clip to the rolling window. Never bridge missing, charging or long gaps.
    Process-local monotonic times are not cloud measurement timestamps.
    """
    def __init__(self, config, summary_interval):
        self.config = config
        self.max_gap = 2.5 * summary_interval
        self.segments = deque()
        self.previous = None

    def reset(self):
        self.segments.clear()
        self.previous = None

    def update(self, values, now):
        cfg = self.config
        soc = values.get("battery_soc_percent")
        soc = soc if finite_number(soc) and 0 <= soc <= 100 else None
        power = values.get("battery_power_w")
        discharge = (values.get("battery_direction") == "discharging"
                     and finite_number(power) and power >= 0)
        avg = None
        coverage = 0.0
        if not discharge:
            self.reset()
        else:
            if self.previous is not None:
                start, previous_power = self.previous
                if 0 < now - start <= self.max_gap:
                    self.segments.append((start, now, previous_power))
                else:
                    self.reset()
            self.previous = (now, power)
            boundary = now - cfg.window_seconds
            while self.segments and self.segments[0][1] <= boundary:
                self.segments.popleft()
            duration = 0.0
            integral = 0.0
            for start, end, watts in self.segments:
                elapsed = end - max(start, boundary)
                duration += elapsed
                integral += watts * elapsed
            coverage = min(100.0, 100 * duration / cfg.window_seconds)
            if duration >= 0.8 * cfg.window_seconds:
                avg = integral / duration

        stored = cfg.capacity_kwh * soc / 100 if soc is not None else None
        usable = (cfg.capacity_kwh * max(0, soc - cfg.cutoff_soc) / 100
                  if soc is not None and cfg.cutoff_soc is not None else None)
        runtime = None
        if discharge and usable is not None:
            if usable == 0:
                runtime = 0.0
            elif avg is not None and avg >= 1 and power > 0:
                runtime = usable * 1000 / avg
        return {
            "battery_nominal_capacity_kwh": cfg.capacity_kwh,
            "battery_estimated_remaining_kwh": round(stored, 4) if stored is not None else None,
            "battery_cutoff_soc_percent": cfg.cutoff_soc,
            "battery_estimated_usable_kwh": round(usable, 4) if usable is not None else None,
            "battery_avg_discharge_power_w": round(avg, 2) if avg is not None else None,
            "battery_estimated_runtime_h": round(runtime, 4) if runtime is not None else None,
            "battery_estimate_coverage_percent": round(coverage, 2),
        }
