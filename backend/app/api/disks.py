import asyncio
import os
import re
import shutil
import time
from dataclasses import asdict
from itertools import groupby

import psutil
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.dependencies import get_current_user
from app.models.user import User
from app.services import smart as smart_svc
from app.services import nas

router = APIRouter(prefix="/disks", tags=["disks"])

_GB = 1024 ** 3
_MB = 1024 ** 2

_SMART_REFRESH_COOLDOWN = 60  # seconds — smartctl spawns a subprocess per physical disk
_last_smart_refresh_ts: float = 0.0

# Real block-storage device names (bare metal + common VPS bus types) whose
# partitions should be grouped under one physical-disk card. Deliberately
# excludes loop/tmpfs/etc. so unrelated virtual mounts never get merged.
_REAL_DISK_RE = re.compile(
    r"^/dev/(sd[a-z]+|hd[a-z]+|vd[a-z]+|xvd[a-z]+|nvme\d+n\d+|mmcblk\d+)(p?\d+)?$"
)

_VIRTUAL_FSTYPES = {
    "squashfs", "tmpfs", "devtmpfs", "sysfs", "proc", "procfs",
    "cgroup", "cgroup2", "pstore", "bpf", "tracefs", "debugfs",
    "securityfs", "fusectl", "hugetlbfs", "mqueue", "devpts",
    "overlay", "aufs", "ramfs", "efivarfs", "binfmt_misc", "nsfs",
    "configfs", "selinuxfs", "autofs", "sockfs", "pipefs",
    "anon_inodefs", "rpc_pipefs", "nfsd", "fuse",
}


class SmartResult(BaseModel):
    device: str
    model: str
    serial: str
    firmware: str
    drive_type: str
    capacity_bytes: int | None
    health: str
    health_percentage: float | None
    health_assessment: str
    health_basis: str
    health_notes: list[str] | None
    temperature_c: int | None
    temperature_sensors_c: list[int | None] | None
    highest_temperature_c: int | None
    power_on_hours: int | None
    power_cycle_count: int | None
    start_stop_count: int | None
    load_cycle_count: int | None
    reallocated_sectors: int | None
    pending_sectors: int | None
    uncorrectable_errors: int | None
    reported_uncorrectable_errors: int | None
    command_timeouts: int | None
    crc_errors: int | None
    wear_percentage_used: int | None
    rated_endurance_tbw: float | None
    lifetime_written_tb: float | None
    tbw_used_percent: float | None
    effective_wear_percent: float | None
    critical_warning: int | None
    available_spare_percent: int | None
    available_spare_threshold: int | None
    unsafe_shutdowns: int | None
    media_errors: int | None
    error_log_entries: int | None
    error_log_context: str | None
    data_read_bytes: int | None
    data_written_bytes: int | None
    last_checked: str
    error: str | None


class DiskInfo(BaseModel):
    device: str
    mountpoint: str
    extra_mounts: list[str]
    physical_device: str
    fstype: str
    opts: str
    total_gb: float
    used_gb: float
    free_gb: float
    usage_percent: float
    read_mb_s: float
    write_mb_s: float
    is_removable: bool
    is_virtual: bool
    can_unmount: bool
    bus_type: str
    smart: SmartResult | None
    mounted: bool = True


class UnmountRequest(BaseModel):
    mountpoint: str


class ActionResponse(BaseModel):
    success: bool
    output: str


def _is_virtual(device: str, fstype: str) -> bool:
    if fstype.lower() in _VIRTUAL_FSTYPES:
        return True
    dev = device.replace("/dev/", "")
    return dev.startswith("loop")


def _get_bus_type(device: str) -> str:
    dev = os.path.basename(smart_svc.physical_device(device))
    if dev.startswith("nvme"):
        return "nvme"
    if dev.startswith("mmcblk"):
        return "mmc"
    if dev.startswith("loop"):
        return "virtual"
    sys_path = f"/sys/block/{dev}"
    if not os.path.exists(sys_path):
        return "unknown"
    try:
        real_path = os.path.realpath(sys_path)
        if "/usb" in real_path:
            return "usb"
    except OSError:
        pass
    return "sata"


def _can_unmount(device: str, mountpoint: str) -> bool:
    if mountpoint == "/":
        return False
    bus = _get_bus_type(device)
    return bus in ("usb", "mmc")


def _is_removable(device: str) -> bool:
    # Ask the kernel rather than guess from the device name or mountpoint —
    # SATA, USB, and virtio-SCSI disks can all show up as /dev/sd*, and /mnt/
    # is a common convention for mounting *permanent* server data disks too.
    # /sys/block/<dev>/removable is the actual hardware flag.
    base = smart_svc.physical_device(device).replace("/dev/", "")
    try:
        with open(f"/sys/block/{base}/removable") as f:
            return f.read().strip() == "1"
    except OSError:
        return False


def _smart_model(result: smart_svc.SmartResult) -> SmartResult:
    return SmartResult.model_validate(asdict(result))


def _smart_response(phys: str) -> SmartResult | None:
    result = smart_svc.get_cache().get(phys)
    return _smart_model(result) if result is not None else None


def _primary_mount(mounts: list[str]) -> str:
    if "/" in mounts:
        return "/"
    return min(mounts, key=len)


def _group_key(device: str) -> str:
    # Group sibling partitions (e.g. /boot, /boot/efi) of the same physical
    # disk into one card instead of listing each as its own "disk".
    return smart_svc.physical_device(device) if _REAL_DISK_RE.match(device) else device


@router.get("", response_model=list[DiskInfo])
async def list_disks(_: User = Depends(get_current_user), include_unmounted: bool = False):
    loop = asyncio.get_event_loop()
    partitions = await loop.run_in_executor(None, lambda: psutil.disk_partitions(all=False))

    raw: list[tuple] = []
    for p in partitions:
        try:
            usage = await loop.run_in_executor(None, lambda mp=p.mountpoint: psutil.disk_usage(mp))
            raw.append((p, usage))
        except PermissionError:
            continue

    # Group by physical disk: same device bind-mounted at multiple paths, and
    # sibling partitions (e.g. /boot, /boot/efi) of the same real disk, both
    # collapse into one card instead of showing as separate disks.
    raw.sort(key=lambda t: _group_key(t[0].device))
    results: list[DiskInfo] = []

    for _key, group in groupby(raw, key=lambda t: _group_key(t[0].device)):
        group_list = list(group)
        mounts = [t[0].mountpoint for t in group_list]
        primary_mp = _primary_mount(mounts)
        extra_mounts = [m for m in mounts if m != primary_mp]

        primary_part, primary_usage = next(t for t in group_list if t[0].mountpoint == primary_mp)
        device = primary_part.device
        fstype = primary_part.fstype or "unknown"
        phys = smart_svc.physical_device(device)

        results.append(DiskInfo(
            device=device,
            mountpoint=primary_mp,
            extra_mounts=extra_mounts,
            physical_device=phys,
            fstype=fstype,
            opts=primary_part.opts or "",
            total_gb=primary_usage.total / _GB,
            used_gb=primary_usage.used / _GB,
            free_gb=primary_usage.free / _GB,
            usage_percent=primary_usage.percent,
            read_mb_s=0.0,
            write_mb_s=0.0,
            is_removable=_is_removable(device),
            is_virtual=_is_virtual(device, fstype),
            can_unmount=_can_unmount(device, primary_mp),
            bus_type=_get_bus_type(device),
            smart=_smart_response(phys),
        ))

    if include_unmounted:
        mounted_devices = {disk.physical_device for disk in results}
        for device, reading in sorted(smart_svc.get_cache().items()):
            if device in mounted_devices:
                continue
            results.append(DiskInfo(
                device=device, mountpoint="", extra_mounts=[], physical_device=device,
                fstype="", opts="", total_gb=(reading.capacity_bytes or 0) / _GB,
                used_gb=0, free_gb=0, usage_percent=0, read_mb_s=0, write_mb_s=0,
                is_removable=_is_removable(device), is_virtual=False, can_unmount=False,
                bus_type=_get_bus_type(device), smart=_smart_model(reading), mounted=False,
            ))

    return results


@router.get("/nas")
async def nas_inventory(_: User = Depends(get_current_user)):
    return await nas.inventory()


@router.post("/smart/refresh", response_model=list[SmartResult])
async def refresh_smart(_: User = Depends(get_current_user)):
    """Trigger an immediate SMART scan of all physical drives."""
    global _last_smart_refresh_ts
    now = time.monotonic()
    elapsed = now - _last_smart_refresh_ts
    if elapsed < _SMART_REFRESH_COOLDOWN:
        retry_after = max(1, int(_SMART_REFRESH_COOLDOWN - elapsed))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"SMART scan already triggered recently. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
    _last_smart_refresh_ts = now
    await smart_svc.scan_all()
    return [_smart_model(result) for result in smart_svc.get_cache().values()]


@router.post("/unmount", response_model=ActionResponse)
async def unmount_disk(body: UnmountRequest, _: User = Depends(get_current_user)):
    if not body.mountpoint or body.mountpoint == "/":
        raise HTTPException(status_code=400, detail="Cannot unmount root filesystem")

    partitions = await asyncio.get_event_loop().run_in_executor(
        None, lambda: psutil.disk_partitions(all=False)
    )
    part = next((p for p in partitions if p.mountpoint == body.mountpoint), None)
    if not part:
        raise HTTPException(status_code=404, detail="Mountpoint not found")
    if not _can_unmount(part.device, part.mountpoint):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot unmount {part.device} — only USB and removable drives may be unmounted",
        )

    if not shutil.which("umount"):
        raise HTTPException(status_code=503, detail="umount not available on this system")

    proc = await asyncio.create_subprocess_exec(
        "umount", body.mountpoint,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    output = (stdout + stderr).decode(errors="replace").strip()
    success = proc.returncode == 0

    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=output or "umount failed",
        )

    return ActionResponse(success=True, output=output or "Unmounted successfully")


@router.post("/check", response_model=ActionResponse)
async def check_disk(body: UnmountRequest, _: User = Depends(get_current_user)):
    """Run a read-only fsck check on the device at the given mountpoint."""
    partitions = await asyncio.get_event_loop().run_in_executor(
        None, lambda: psutil.disk_partitions(all=False)
    )
    part = next((p for p in partitions if p.mountpoint == body.mountpoint), None)
    if not part:
        raise HTTPException(status_code=404, detail="Mountpoint not found")

    if not shutil.which("fsck"):
        raise HTTPException(status_code=503, detail="fsck not available on this system")

    proc = await asyncio.create_subprocess_exec(
        "fsck", "-n", part.device,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    output = (stdout + stderr).decode(errors="replace").strip()

    return ActionResponse(
        success=proc.returncode in (0, 1),
        output=output or "No output from fsck",
    )
