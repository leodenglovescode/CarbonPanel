"""Background SMART scanner.

Runs a read-only smartctl health/attribute scan at startup and every 24 h.
Results are cached in memory; the disks API reads from the cache.
"""

import asyncio
import json
import logging
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

_SCAN_INTERVAL = 86_400  # 24 hours
_RETRY_INTERVAL = 300  # retry transient errors and detect hot-plugged drives
_SMART_HELPER = Path("/usr/local/libexec/carbonpanel-smart")
_DEVICE_NAMES = re.compile(r"(?:sd[a-z]+|hd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)")
# Match smartctl's bound for normalized ATA hours and discard packed counters.
_MAX_POWER_ON_HOURS = 0xFF_FFFF

# NVMe does not expose the manufacturer's rated TBW through SMART. Keep this
# catalogue explicit and model-specific so a value is never guessed from
# capacity. Add entries only from a manufacturer's published endurance rating.
_RATED_ENDURANCE_TBW: dict[str, float] = {
    "KINGSTON SNV2S4000G": 1280.0,
}


@dataclass
class SmartResult:
    device: str
    model: str = "Unknown"
    serial: str = ""
    firmware: str = ""
    drive_type: str = "unknown"       # hdd | ssd | nvme | unknown
    capacity_bytes: int | None = None
    health: str = "UNKNOWN"          # PASSED | FAILED | UNKNOWN
    health_percentage: float | None = None
    health_assessment: str = "Unknown"
    health_basis: str = ""
    health_notes: list[str] | None = None
    temperature_c: int | None = None
    temperature_sensors_c: list[int | None] | None = None
    highest_temperature_c: int | None = None
    power_on_hours: int | None = None
    power_cycle_count: int | None = None
    start_stop_count: int | None = None
    load_cycle_count: int | None = None
    reallocated_sectors: int | None = None
    pending_sectors: int | None = None
    uncorrectable_errors: int | None = None
    reported_uncorrectable_errors: int | None = None
    command_timeouts: int | None = None
    crc_errors: int | None = None
    wear_percentage_used: int | None = None
    rated_endurance_tbw: float | None = None
    lifetime_written_tb: float | None = None
    tbw_used_percent: float | None = None
    effective_wear_percent: float | None = None
    critical_warning: int | None = None
    available_spare_percent: int | None = None
    available_spare_threshold: int | None = None
    unsafe_shutdowns: int | None = None
    media_errors: int | None = None
    error_log_entries: int | None = None
    error_log_context: str | None = None
    data_read_bytes: int | None = None
    data_written_bytes: int | None = None
    last_checked: str = ""
    error: str | None = None


# module-level cache: physical_device → SmartResult
_cache: dict[str, SmartResult] = {}
_task: asyncio.Task | None = None


def get_cache() -> dict[str, SmartResult]:
    return _cache


def physical_device(partition_device: str) -> str:
    """Strip partition suffix to get the block device name."""
    if partition_device.startswith("/dev/") and os.path.islink(partition_device):
        partition_device = os.path.realpath(partition_device)
    dev = partition_device.removeprefix("/dev/")
    # NVMe: nvme0n1p2 → nvme0n1
    m = re.match(r"^(nvme\d+n\d+)p\d+$", dev)
    if m:
        return f"/dev/{m.group(1)}"
    # eMMC/SD: mmcblk0p1 → mmcblk0
    m = re.match(r"^(mmcblk\d+)p\d+$", dev)
    if m:
        return f"/dev/{m.group(1)}"
    # SATA / SCSI: sda1 → sda, hda2 → hda
    m = re.match(r"^([a-z]+[a-z])\d+$", dev)
    if m:
        return f"/dev/{m.group(1)}"
    # Already a base device
    return partition_device


async def _list_physical_devices() -> list[str]:
    """Return base block devices from /sys/block (non-virtual)."""
    return [
        f"/dev/{name}" for name in await asyncio.to_thread(os.listdir, "/sys/block")
        if _DEVICE_NAMES.fullmatch(name)
    ]


def _parse_json(
    data: dict,
    device: str,
    previous: SmartResult | None = None,
) -> SmartResult:
    passed = (data.get("smart_status") or {}).get("passed")
    nvme = data.get("nvme_smart_health_information_log")
    warning = _int_value(nvme.get("critical_warning")) if isinstance(nvme, dict) else None
    if passed is False or (warning is not None and warning != 0):
        health = "FAILED"
    elif passed is True or warning == 0:
        health = "PASSED"
    else:
        health = "UNKNOWN"

    rotation_rate = data.get("rotation_rate")
    protocol = str(data.get("device", {}).get("protocol", "")).lower()
    if "nvme" in protocol or device.startswith("/dev/nvme"):
        drive_type = "nvme"
    elif rotation_rate == 0:
        drive_type = "ssd"
    elif isinstance(rotation_rate, int) and rotation_rate > 0:
        drive_type = "hdd"
    else:
        drive_type = "unknown"

    result = SmartResult(
        device=device,
        model=data.get("model_name") or data.get("model_family") or "Unknown",
        serial=data.get("serial_number") or "",
        firmware=data.get("firmware_version") or "",
        drive_type=drive_type,
        capacity_bytes=_nested_int(data, "user_capacity", "bytes"),
        health=health,
        last_checked=_iso_now(),
    )
    result.rated_endurance_tbw = _rated_endurance_tbw(result.model)

    temp = data.get("temperature")
    if isinstance(temp, dict):
        result.temperature_c = _int_value(temp.get("current"))

    if isinstance(nvme, dict):
        result.critical_warning = _int_value(nvme.get("critical_warning"))
        result.power_cycle_count = _int_value(nvme.get("power_cycles"))
        result.unsafe_shutdowns = _int_value(nvme.get("unsafe_shutdowns"))
        result.media_errors = _int_value(nvme.get("media_errors"))
        result.error_log_entries = _int_value(nvme.get("num_err_log_entries"))
        result.wear_percentage_used = _int_value(nvme.get("percentage_used"))
        result.available_spare_percent = _int_value(nvme.get("available_spare"))
        result.available_spare_threshold = _int_value(nvme.get("available_spare_threshold"))
        result.data_read_bytes = _nvme_data_bytes(nvme.get("data_units_read"))
        result.data_written_bytes = _nvme_data_bytes(nvme.get("data_units_written"))
        result.temperature_sensors_c = _temperature_sensors(
            nvme.get("temperature_sensors")
        )
        nvme_composite = _int_value(nvme.get("temperature"))
        if result.temperature_c is None:
            result.temperature_c = nvme_composite
        reported_sensors = [
            value for value in (result.temperature_sensors_c or []) if value is not None
        ]
        result.highest_temperature_c = (
            max(reported_sensors) if reported_sensors else result.temperature_c
        )
        if result.data_written_bytes is not None:
            result.lifetime_written_tb = result.data_written_bytes / 1_000_000_000_000
        if result.rated_endurance_tbw and result.lifetime_written_tb is not None:
            result.tbw_used_percent = (
                result.lifetime_written_tb / result.rated_endurance_tbw * 100
            )
        wear_sources = [
            value
            for value in [result.tbw_used_percent, result.wear_percentage_used]
            if value is not None
        ]
        result.effective_wear_percent = max(wear_sources) if wear_sources else None

        messages = data.get("smartctl", {}).get("messages", [])
        invalid_field = any(
            "invalid field in command" in str(message.get("string", "")).lower()
            for message in messages
            if isinstance(message, dict)
        )
        if invalid_field:
            result.error_log_context = (
                "An unsupported NVMe command returned Invalid Field in Command. "
                "This is a command/protocol error, not a NAND media failure, and "
                "is separate from media errors."
            )
        elif result.error_log_entries is not None:
            result.error_log_context = (
                "NVMe error-log entries are command/protocol records, not media-error "
                "counts. Media failures are shown "
                "separately."
            )

    attrs_table = (data.get("ata_smart_attributes") or {}).get("table") or []
    attrs = {
        a.get("id"): a
        for a in attrs_table
        if isinstance(a, dict) and a.get("id") is not None
    }
    # smartctl interprets the drive-specific units and packed fields before
    # writing power_on_time.hours. Attribute 9's raw value can include more
    # than hours or be measured in another unit.
    hours = _nested_int(data, "power_on_time", "hours")
    if hours is None:
        if isinstance(nvme, dict):
            hours = _int_value(nvme.get("power_on_hours"))
        elif (attribute := attrs.get(9)) and attribute.get("name") in (None, "Power_On_Hours"):
            raw = attribute.get("raw")
            if isinstance(raw, dict):
                formatted = raw.get("string")
                if formatted is None or str(formatted).isdecimal():
                    hours = _raw_int(attribute)
    if hours is not None and 0 <= hours <= _MAX_POWER_ON_HOURS:
        result.power_on_hours = hours
    if 12 in attrs:
        result.power_cycle_count = _raw_int(attrs[12])
    if 4 in attrs:
        result.start_stop_count = _raw_int(attrs[4])
    if 193 in attrs:
        result.load_cycle_count = _raw_int(attrs[193])
    if 5 in attrs:
        result.reallocated_sectors = _raw_int(attrs[5])
    if 187 in attrs:
        result.reported_uncorrectable_errors = _raw_int(attrs[187])
    if 188 in attrs:
        result.command_timeouts = _raw_int(attrs[188])
    if 197 in attrs:
        result.pending_sectors = _raw_int(attrs[197])
    if 198 in attrs:
        result.uncorrectable_errors = _raw_int(attrs[198])
    if 199 in attrs:
        result.crc_errors = _raw_int(attrs[199])

    # Vendor ATA SSDs expose remaining life through different attributes. The
    # normalized value is more portable than the vendor-specific raw payload.
    if result.drive_type == "ssd":
        for attr_id in (202, 231, 233, 177):
            attr = attrs.get(attr_id)
            if not attr or not re.search(
                r"life.*(?:remain|left)|(?:remain|left).*life|wear_leveling",
                str(attr.get("name", "")), re.IGNORECASE,
            ):
                continue
            remaining = _normalized_int(attr)
            if remaining is not None and 0 <= remaining <= 100:
                result.wear_percentage_used = 100 - remaining
                break

    if (
        result.drive_type == "ssd"
        and result.effective_wear_percent is None
        and result.wear_percentage_used is not None
    ):
        result.effective_wear_percent = float(result.wear_percentage_used)

    _calculate_health(result, previous)
    return result


def _raw_int(attr: dict) -> int | None:
    try:
        return _int_value(attr["raw"]["value"])
    except (KeyError, TypeError, ValueError):
        return None


def _normalized_int(attr: dict) -> int | None:
    return _int_value(attr.get("value"))


def _int_value(value: object) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        if re.fullmatch(r"0[xX][\da-fA-F]+", cleaned):
            return int(cleaned, 16)
        match = re.search(r"-?\d+", cleaned)
        if match:
            return int(match.group())
    return None


def _nested_int(data: dict, *keys: str) -> int | None:
    value: object = data
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return _int_value(value)


def _nvme_data_bytes(value: object) -> int | None:
    units = _int_value(value)
    # NVMe SMART data units are defined as thousands of 512-byte units.
    return units * 512_000 if units is not None else None


def _rated_endurance_tbw(model: str) -> float | None:
    normalized = " ".join(model.upper().split())
    return _RATED_ENDURANCE_TBW.get(normalized)


def _temperature_sensors(value: object) -> list[int | None] | None:
    if isinstance(value, list):
        raw_sensors = value
    elif isinstance(value, dict):
        raw_sensors = list(value.values())
    else:
        return None
    sensors = [
        parsed if (parsed := _int_value(item)) is not None and parsed > 0 else None
        for item in raw_sensors
    ]
    return sensors if any(item is not None for item in sensors) else None


def _calculate_health(result: SmartResult, previous: SmartResult | None) -> None:
    """Summarize reported conditions without synthesizing a health percentage."""
    result.health_assessment = {"PASSED": "Passed", "FAILED": "Critical"}.get(
        result.health, "Unknown",
    )
    notes = []
    for field, label in (
        ("reallocated_sectors", "reallocated sectors"),
        ("pending_sectors", "pending sectors"),
        ("uncorrectable_errors", "uncorrectable sectors"),
        ("reported_uncorrectable_errors", "reported uncorrectable errors"),
        ("media_errors", "media/data-integrity errors"),
    ):
        value = getattr(result, field)
        if value:
            prior = getattr(previous, field) if (
                previous and result.serial and result.serial == previous.serial
            ) else None
            change = (
                f" (+{value - prior} since the previous scan)"
                if prior is not None and value > prior else ""
            )
            notes.append(f"{value} {label}{change}.")
    if (
        result.available_spare_percent is not None
        and result.available_spare_threshold is not None
        and result.available_spare_percent < result.available_spare_threshold
    ):
        notes.append(
            f"Available spare ({result.available_spare_percent}%) is below its "
            f"{result.available_spare_threshold}% threshold."
        )
    if notes and result.health != "FAILED":
        result.health_assessment = "Warning"
    if result.critical_warning:
        notes.append(f"NVMe critical-warning flags: 0x{result.critical_warning:02x}.")
    if result.crc_errors:
        notes.append(f"{result.crc_errors} interface CRC errors reported.")
    result.health_notes = notes


def _has_readings(result: SmartResult) -> bool:
    return result.health != "UNKNOWN" or any(
        getattr(result, field) is not None for field in (
            "temperature_c", "highest_temperature_c", "power_on_hours", "power_cycle_count",
            "start_stop_count", "load_cycle_count", "reallocated_sectors", "pending_sectors",
            "uncorrectable_errors", "reported_uncorrectable_errors", "command_timeouts",
            "crc_errors", "wear_percentage_used", "critical_warning", "available_spare_percent",
            "unsafe_shutdowns", "media_errors", "error_log_entries", "data_read_bytes",
            "data_written_bytes",
        )
    )


def _iso_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _smartctl_args(device: str, *, sat: bool = False) -> tuple[str, ...]:
    if os.geteuid() != 0 and _SMART_HELPER.is_file():
        return ("/usr/bin/sudo", "-n", str(_SMART_HELPER), device, *(("sat",) if sat else ()))
    if re.fullmatch(r"/dev/nvme[0-9]+n[0-9]+", device):
        # Some NVMe controllers log an error for the optional self-test log read.
        return ("smartctl", "-H", "-A", "-i", "-j", device)
    return ("smartctl", "-a", "-j", *(("-d", "sat") if sat else ()), device)


async def _read_device(device: str, *, sat: bool = False) -> SmartResult:
    proc = await asyncio.create_subprocess_exec(
        *_smartctl_args(device, sat=sat),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
    except (TimeoutError, asyncio.CancelledError):
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.communicate()
        raise

    rc = proc.returncode or 0
    detail = stderr.decode(errors="replace").strip()
    try:
        data = json.loads(stdout) if stdout.strip() else {}
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
    except ValueError:
        return SmartResult(
            device=device, error=detail or "smartctl did not return valid JSON.",
            last_checked=_iso_now(),
        )
    messages = [
        str(message["string"])
        for message in data.get("smartctl", {}).get("messages", [])
        if isinstance(message, dict)
        and message.get("string")
        and message.get("severity") == "error"
    ]
    detail = "; ".join(messages) or detail
    if rc < 0 or rc & 3:
        return SmartResult(
            device=device, error=detail or f"smartctl exited with status {rc}",
            last_checked=_iso_now(),
        )
    # Bit 3 is an overall SMART failure; bit 4 is an ATA attribute threshold.
    if rc & 8:
        data["smart_status"] = {"passed": False}
    result = _parse_json(data, device, previous=_cache.get(device))
    if rc & 16:
        result.health_notes.append(
            "A current SMART attribute is at or below its failure threshold."
        )
        if result.health != "FAILED":
            result.health_assessment = "Warning"
    if not (rc & 16 or _has_readings(result)):
        result.error = detail or "This device did not report SMART health or attributes."
    return result


async def _scan_device(device: str) -> SmartResult:
    if not _SMART_HELPER.is_file() and not shutil.which("smartctl"):
        return SmartResult(
            device=device, error="smartctl not installed", last_checked=_iso_now(),
        )
    try:
        result = await _read_device(device)
        sysfs = Path("/sys/block") / Path(device).name
        if (
            result.error and re.fullmatch(r"/dev/sd[a-z]+", device)
            and any(part.startswith("usb") for part in sysfs.resolve().parts)
            and any(word in result.error.lower()
                    for word in ("bridge", "device type", "did not report"))
        ):
            sat = await _read_device(device, sat=True)
            if not sat.error:
                return sat
        return result
    except TimeoutError:
        return SmartResult(device=device, error="smartctl timed out", last_checked=_iso_now())
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return SmartResult(device=device, error=str(exc), last_checked=_iso_now())


_scan_lock = asyncio.Lock()


async def scan_all(*, retry_only: bool = False) -> None:
    """Refresh physical drives and discard readings from detached devices."""
    async with _scan_lock:
        devices = set(await _list_physical_devices())
        for device in _cache.keys() - devices:
            del _cache[device]
        if retry_only:
            devices = {
                device for device in devices if device not in _cache or _cache[device].error
            }
        ordered = sorted(devices)
        for offset in range(0, len(ordered), 4):
            batch = ordered[offset:offset + 4]
            for result in await asyncio.gather(*(_scan_device(device) for device in batch)):
                _cache[result.device] = result


class SmartScanner:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _loop(self) -> None:
        # Initial scan shortly after startup
        await asyncio.sleep(5)
        full_scan_at = 0.0
        loop = asyncio.get_running_loop()
        while True:
            try:
                now = loop.time()
                await scan_all(retry_only=now < full_scan_at)
                if now >= full_scan_at:
                    full_scan_at = now + _SCAN_INTERVAL
            except Exception as e:
                log.warning("SMART background scan failed: %s", e)
            await asyncio.sleep(_RETRY_INTERVAL)


smart_scanner = SmartScanner()
