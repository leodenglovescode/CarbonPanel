import json

import pytest

from app.services import smart
from app.services.smart import _parse_json, _smartctl_args


def _attr(attr_id: int, raw: int | str, value: int = 100) -> dict:
    return {"id": attr_id, "value": value, "raw": {"value": raw}}


def test_hdd_smart_exposes_bad_sector_and_lifetime_details():
    result = _parse_json(
        {
            "device": {"protocol": "ATA"},
            "model_name": "Example HDD",
            "serial_number": "HDD123",
            "firmware_version": "1.0",
            "rotation_rate": 7200,
            "user_capacity": {"bytes": 2_000_000_000_000},
            "smart_status": {"passed": True},
            "temperature": {"current": 39},
            "ata_smart_attributes": {
                "table": [
                    _attr(4, 500),
                    _attr(5, "1 sector"),
                    _attr(9, 25_000),
                    _attr(12, 80),
                    _attr(187, 0),
                    _attr(188, 2),
                    _attr(193, 70_000),
                    _attr(197, 2),
                    _attr(198, 0),
                    _attr(199, 4),
                ]
            },
        },
        "/dev/sda",
    )

    assert result.drive_type == "hdd"
    assert result.capacity_bytes == 2_000_000_000_000
    assert result.reallocated_sectors == 1
    assert result.pending_sectors == 2
    assert result.uncorrectable_errors == 0
    assert result.power_on_hours == 25_000
    assert result.power_cycle_count == 80
    assert result.start_stop_count == 500
    assert result.load_cycle_count == 70_000
    assert result.command_timeouts == 2
    assert result.crc_errors == 4
    assert result.health_percentage is None
    assert result.health_assessment == "Warning"
    assert any("2 pending sectors" in note for note in result.health_notes or [])



def test_hdd_warns_on_reallocated_sectors_without_health_percentage():
    result = _parse_json(
        {
            "device": {"protocol": "ATA"},
            "model_name": "Example HDD",
            "rotation_rate": 7200,
            "smart_status": {"passed": True},
            "temperature": {"current": 40},
            "ata_smart_attributes": {
                "table": [
                    _attr(5, 16),
                    _attr(197, 0),
                    _attr(198, 0),
                ]
            },
        },
        "/dev/sda",
    )

    assert result.health_percentage is None
    assert result.health_assessment == "Warning"


@pytest.mark.parametrize(
    ("normalized", "name", "raw", "formatted", "expected"),
    [
        (3484, "Power_On_Hours_and_Msec", 162740605816220, "3484h+00m+37.891s", 3484),
        (0, "Power_On_Hours_and_Msec", 162740605816220, "3484h+00m+37.891s", 0),
        (None, "Power_On_Hours", 162740605816220, "162740605816220", None),
        (None, "Power_On_Hours", 120, "2h+00m", None),
        (None, "Power_On_Minutes", 120, "120", None),
        (None, "Power_On_Hours", 3484, "3484", 3484),
    ],
)
def test_ata_power_on_time_prefers_normalized_hours(normalized, name, raw, formatted, expected):
    attribute = _attr(9, raw)
    attribute["name"] = name
    attribute["raw"]["string"] = formatted
    result = _parse_json({
        "power_on_time": {"hours": normalized},
        "ata_smart_attributes": {"table": [attribute]},
    }, "/dev/sda")

    assert result.power_on_hours == expected


def test_hdd_reports_each_sector_counter():
    result = _parse_json(
        {
            "device": {"protocol": "ATA"},
            "model_name": "Example HDD",
            "rotation_rate": 7200,
            "smart_status": {"passed": True},
            "temperature": {"current": 40},
            "ata_smart_attributes": {
                "table": [
                    _attr(5, 16),
                    _attr(187, 16),
                    _attr(197, 16),
                    _attr(198, 16),
                ]
            },
        },
        "/dev/sda",
    )

    assert result.health_percentage is None
    assert result.health_assessment == "Warning"


def _hdd_with_uncorrectable(count: int, *, temperature: int = 40) -> dict:
    return {
        "device": {"protocol": "ATA"},
        "model_name": "Example HDD",
        "serial_number": "HDD123",
        "rotation_rate": 7200,
        "smart_status": {"passed": True},
        "temperature": {"current": temperature},
        "ata_smart_attributes": {
            "table": [
                _attr(5, 0),
                _attr(197, 0),
                _attr(198, count),
            ]
        },
    }


def test_hdd_exposes_uncorrectable_sectors_as_a_count():
    result = _parse_json(_hdd_with_uncorrectable(69), "/dev/sda")

    assert result.health_percentage is None
    assert result.health_assessment == "Warning"
    assert "69 uncorrectable sectors." in result.health_notes


def test_hdd_static_uncorrectable_count_has_no_trend():
    previous = _parse_json(_hdd_with_uncorrectable(300), "/dev/sda")
    result = _parse_json(
        _hdd_with_uncorrectable(300),
        "/dev/sda",
        previous=previous,
    )

    assert result.health_percentage is None
    assert result.health_assessment == "Warning"
    assert not any("since the previous scan" in note for note in result.health_notes or [])


def test_hdd_growing_uncorrectable_count_reports_observed_change():
    previous = _parse_json(_hdd_with_uncorrectable(69), "/dev/sda")
    result = _parse_json(
        _hdd_with_uncorrectable(300),
        "/dev/sda",
        previous=previous,
    )

    assert result.health_percentage is None
    assert result.health_assessment == "Warning"
    assert any("+231 since the previous scan" in note for note in result.health_notes or [])


def test_kingston_nvme_health_uses_tbw_when_reported_wear_rounds_to_zero():
    result = _parse_json(
        {
            "device": {"protocol": "NVMe"},
            "model_name": "KINGSTON SNV2S4000G",
            "smart_status": {"passed": True},
            "temperature": {"current": 50},
            "smartctl": {
                "messages": [
                    {
                        "severity": "error",
                        "string": "Read Self-test Log failed: Invalid Field in Command",
                    }
                ]
            },
            "nvme_smart_health_information_log": {
                "critical_warning": 0,
                "temperature": 50,
                "temperature_sensors": [50, 69],
                "percentage_used": 0,
                "available_spare": 100,
                "available_spare_threshold": 10,
                "data_units_read": 1_000_000,
                "data_units_written": 57_988_281,
                "unsafe_shutdowns": 20,
                "media_errors": 0,
                "num_err_log_entries": 987_654,
            },
        },
        "/dev/nvme0n1",
    )

    assert result.rated_endurance_tbw == 1280
    assert result.lifetime_written_tb == pytest.approx(29.69, abs=0.001)
    assert result.tbw_used_percent == pytest.approx(2.3195, abs=0.0001)
    assert result.effective_wear_percent == pytest.approx(2.3195, abs=0.0001)
    assert result.health_percentage is None
    assert result.health_assessment == "Passed"
    assert result.critical_warning == 0
    assert result.temperature_c == 50
    assert result.temperature_sensors_c == [50, 69]
    assert result.highest_temperature_c == 69
    assert result.reallocated_sectors is None
    assert result.pending_sectors is None
    assert result.uncorrectable_errors is None
    assert "command/protocol error" in (result.error_log_context or "")
    assert result.health_notes == []


def test_nvme_health_uses_maximum_of_tbw_and_reported_wear():
    result = _parse_json(
        {
            "device": {"protocol": "NVMe"},
            "model_name": "KINGSTON SNV2S4000G",
            "smart_status": {"passed": True},
            "nvme_smart_health_information_log": {
                "critical_warning": 0,
                "percentage_used": 8,
                "data_units_written": 57_988_281,
                "media_errors": 0,
            },
        },
        "/dev/nvme0n1",
    )

    assert result.tbw_used_percent == pytest.approx(2.3195, abs=0.0001)
    assert result.effective_wear_percent == 8
    assert result.health_percentage is None
    assert result.health_assessment == "Passed"


def test_nvme_scan_avoids_optional_self_test_log_command(monkeypatch):
    monkeypatch.setattr(smart.os, "geteuid", lambda: 0)
    args = _smartctl_args("/dev/nvme0n1")

    assert args == ("smartctl", "-H", "-A", "-i", "-j", "/dev/nvme0n1")
    assert "-a" not in args
    assert "selftest" not in args


def test_nvme_health_uses_endurance_and_extended_counters():
    result = _parse_json(
        {
            "device": {"protocol": "NVMe"},
            "model_name": "Example NVMe",
            "smart_status": {"passed": True},
            "temperature": {"current": 42},
            "nvme_smart_health_information_log": {
                "critical_warning": 0,
                "percentage_used": 12,
                "available_spare": 98,
                "available_spare_threshold": 10,
                "data_units_read": 10,
                "data_units_written": "20",
                "power_cycles": 40,
                "power_on_hours": 8_000,
                "unsafe_shutdowns": 3,
                "media_errors": 0,
                "num_err_log_entries": 1,
            },
        },
        "/dev/nvme0n1",
    )

    assert result.drive_type == "nvme"
    assert result.wear_percentage_used == 12
    assert result.health_percentage is None
    assert result.health_assessment == "Passed"
    assert result.available_spare_percent == 98
    assert result.data_read_bytes == 5_120_000
    assert result.data_written_bytes == 10_240_000
    assert result.media_errors == 0
    assert result.unsafe_shutdowns == 3


def test_failed_smart_reports_failure_without_synthesizing_zero():
    result = _parse_json(
        {
            "rotation_rate": 7200,
            "smart_status": {"passed": False},
            "ata_smart_attributes": {"table": []},
        },
        "/dev/sdb",
    )

    assert result.health == "FAILED"
    assert result.health_percentage is None
    assert result.health_assessment == "Critical"


@pytest.mark.parametrize("payload", [
    {"model_name": "Identity only", "rotation_rate": 7200},
    {"nvme_smart_health_information_log": {}},
])
@pytest.mark.asyncio
async def test_identity_or_empty_nvme_log_never_reports_health(monkeypatch, payload):
    class Process:
        returncode = 0

        async def communicate(self):
            return json.dumps(payload).encode(), b""

    async def spawn(*args, **kwargs):
        return Process()

    monkeypatch.setattr(smart.asyncio, "create_subprocess_exec", spawn)
    result = await smart._read_device("/dev/nvme0n1")
    assert result.health == "UNKNOWN"
    assert result.health_percentage is None
    assert result.error


@pytest.mark.parametrize("status, health", [(8, "FAILED"), (16, "PASSED")])
@pytest.mark.asyncio
async def test_smart_exit_flags_preserve_the_reported_health(monkeypatch, status, health):
    class Process:
        returncode = status

        async def communicate(self):
            return b'{"smart_status": {"passed": true}}', b""

    async def spawn(*args, **kwargs):
        return Process()

    monkeypatch.setattr(smart.asyncio, "create_subprocess_exec", spawn)
    result = await smart._read_device("/dev/sda")
    assert result.health == health
    assert result.health_percentage is None
    assert result.error is None
