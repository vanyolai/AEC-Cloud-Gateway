import pytest

from aec_cloud_gateway.battery_estimate import BatteryConfig, BatteryEstimator, ESTIMATE_FIELDS
from aec_cloud_gateway.gateway import Config


def sample(soc=24, power=500, direction="discharging"):
    return {"battery_soc_percent": soc, "battery_power_w": power,
            "battery_direction": direction, "battery_capacity_kwh": None,
            "battery_remaining_kwh": None}


def test_optional_config():
    assert BatteryConfig.from_env({}) is None
    config = BatteryConfig.from_env({"AEC_BATTERY_CAPACITY_KWH": "32"})
    assert config == BatteryConfig(32, None, 1800)
    for env in ({"AEC_BATTERY_CAPACITY_KWH": "nan"},
                {"AEC_BATTERY_CAPACITY_KWH": "0"},
                {"AEC_BATTERY_CUTOFF_SOC_PERCENT": "20"},
                {"AEC_BATTERY_CAPACITY_KWH": "32", "AEC_BATTERY_CUTOFF_SOC_PERCENT": "100"},
                {"AEC_BATTERY_CAPACITY_KWH": "32", "AEC_BATTERY_ETA_WINDOW_SECONDS": "0"}):
        with pytest.raises(ValueError):
            BatteryConfig.from_env(env)


def test_rolling_eta_and_original_untouched():
    estimator = BatteryEstimator(BatteryConfig(32, 20), 60)
    raw = sample()
    for now in range(0, 1440, 60):
        result = estimator.update(raw, now)
        assert result["battery_estimated_runtime_h"] is None
    result = estimator.update(raw, 1440)
    assert set(result) == set(ESTIMATE_FIELDS)
    assert result["battery_estimated_remaining_kwh"] == 7.68
    assert result["battery_estimated_usable_kwh"] == 1.28
    assert result["battery_avg_discharge_power_w"] == 500
    assert result["battery_estimated_runtime_h"] == 2.56
    assert result["battery_estimate_coverage_percent"] == 80
    assert raw["battery_capacity_kwh"] is None


def test_missing_cutoff_and_soc():
    estimator = BatteryEstimator(BatteryConfig(32, None), 60)
    result = estimator.update(sample(), 0)
    assert result["battery_estimated_remaining_kwh"] == 7.68
    assert result["battery_estimated_usable_kwh"] is None
    assert result["battery_estimated_runtime_h"] is None
    assert estimator.update(sample(soc=None), 60)["battery_estimated_remaining_kwh"] is None


def test_time_weighted_clip_and_gap_reset():
    e = BatteryEstimator(BatteryConfig(32, 20, 600), 120)
    for t, power in [(0, 100), (120, 300), (240, 500), (360, 700), (480, 900)]:
        e.update(sample(power=power), t)
    result = e.update(sample(power=1000), 660)
    assert result["battery_avg_discharge_power_w"] == 580
    assert result["battery_estimate_coverage_percent"] == 100
    assert e.update(sample(), 1000)["battery_estimate_coverage_percent"] == 0


def test_unknown_direction_and_zero():
    e = BatteryEstimator(BatteryConfig(32, 20, 600), 60)
    for t in range(0, 601, 60):
        e.update(sample(), t)
    assert e.update(sample(power=0), 660)["battery_estimated_runtime_h"] is None
    assert e.update(sample(direction=None, power=None), 720)["battery_estimate_coverage_percent"] == 0
    assert e.update(sample(soc=19), 780)["battery_estimated_runtime_h"] == 0
    e.reset()
    assert e.update(sample(), 840)["battery_estimated_runtime_h"] is None


def test_gateway_configuration():
    cfg = Config.from_env({"AEC_POLL_ENABLED": "true", "AEC_EMAIL": "fake",
                           "AEC_PASSWORD": "fake", "MQTT_HOST": "broker",
                           "AEC_BATTERY_CAPACITY_KWH": "32"})
    assert cfg.battery.capacity_kwh == 32
