import asyncio
import socket
from collections import defaultdict
from ipaddress import ip_address
from typing import Literal

import psutil
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.app_label import AppLabel
from app.models.user import User

router = APIRouter(prefix="/apps", tags=["apps"])

WELL_KNOWN: dict[int, str] = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    25: "SMTP",
    53: "DNS",
    80: "HTTP",
    110: "POP3",
    143: "IMAP",
    443: "HTTPS",
    587: "SMTP/TLS",
    993: "IMAPS",
    995: "POP3S",
    1433: "MSSQL",
    1521: "Oracle DB",
    2375: "Docker",
    2376: "Docker TLS",
    3000: "Node.js / React",
    3306: "MySQL",
    4000: "Dev server",
    5000: "Flask / Dev",
    5173: "Vite",
    5432: "PostgreSQL",
    5601: "Kibana",
    6379: "Redis",
    8000: "Python / Django",
    8080: "HTTP Alt",
    8443: "HTTPS Alt",
    8787: "CarbonPanel",
    9200: "Elasticsearch",
    9300: "Elasticsearch cluster",
    11211: "Memcached",
    15672: "RabbitMQ UI",
    27017: "MongoDB",
    27018: "MongoDB shard",
    28017: "MongoDB HTTP",
}


class AppInfo(BaseModel):
    port: int
    protocol: str
    pid: int | None
    process_name: str
    user: str
    cmdline: str
    auto_label: str
    custom_label: str | None
    bound_addresses: list[str] = Field(default_factory=list)
    binding_scope: Literal["local", "network", "unknown"] = "unknown"


class LabelRequest(BaseModel):
    label: str


class ActionResponse(BaseModel):
    success: bool
    output: str


def _socket_protocol(connection) -> str | None:
    if not connection.laddr:
        return None
    if connection.type == socket.SOCK_STREAM and connection.status == psutil.CONN_LISTEN:
        return "tcp"
    if connection.type == socket.SOCK_DGRAM and not connection.raddr:
        return "udp"
    return None


def _binding_scope(addresses: list[str]) -> Literal["local", "network", "unknown"]:
    if not addresses:
        return "unknown"
    try:
        for address in addresses:
            parsed = ip_address(address.split("%", 1)[0])
            mapped = getattr(parsed, "ipv4_mapped", None)
            if not (mapped or parsed).is_loopback:
                return "network"
    except ValueError:
        return "unknown"
    return "local"


def _process_details(pid: int) -> tuple[str, str, str]:
    try:
        proc = psutil.Process(pid)
        with proc.oneshot():
            return proc.name(), proc.username(), " ".join(proc.cmdline()[:6])
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return "", "", ""


def _get_listening_apps(labels: dict[int, str]) -> list[AppInfo]:
    bindings = defaultdict(list)
    for connection in psutil.net_connections(kind="inet"):
        if protocol := _socket_protocol(connection):
            bindings[connection.laddr.port, protocol].append(connection)

    processes: dict[int, tuple[str, str, str]] = {}
    apps: list[AppInfo] = []
    for (port, protocol), sockets in sorted(bindings.items()):
        addresses = sorted({item.laddr.ip for item in sockets})
        owners = {item.pid for item in sockets}
        pid = next(iter(owners)) if len(owners) == 1 else None
        pname, user, cmdline = "", "", ""
        if pid is not None:
            if pid not in processes:
                processes[pid] = _process_details(pid)
            pname, user, cmdline = processes[pid]
        apps.append(AppInfo(
            port=port,
            protocol=protocol,
            pid=pid,
            process_name=pname,
            user=user,
            cmdline=cmdline,
            auto_label=WELL_KNOWN.get(port, ""),
            custom_label=labels.get(port),
            bound_addresses=addresses,
            binding_scope=_binding_scope(addresses),
        ))
    return apps


@router.get("", response_model=list[AppInfo])
async def list_apps(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(AppLabel))).scalars().all()
    labels = {r.port: r.label for r in rows}

    try:
        return await asyncio.to_thread(_get_listening_apps, labels)
    except psutil.AccessDenied:
        raise HTTPException(status_code=403, detail="Insufficient permissions to read sockets")


@router.put("/{port}/label", response_model=ActionResponse)
async def set_label(
    port: int,
    body: LabelRequest,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not 1 <= port <= 65535:
        raise HTTPException(status_code=400, detail="Port must be 1–65535")

    existing = await db.get(AppLabel, port)
    if existing:
        existing.label = body.label.strip()
    else:
        db.add(AppLabel(port=port, label=body.label.strip()))
    await db.commit()
    return ActionResponse(success=True, output=f"Label set for port {port}")


@router.delete("/{port}/label", response_model=ActionResponse)
async def delete_label(
    port: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(AppLabel).where(AppLabel.port == port))
    await db.commit()
    return ActionResponse(success=True, output=f"Label removed for port {port}")


@router.post("/{port}/kill", response_model=ActionResponse)
async def kill_process(
    port: int,
    _: User = Depends(get_current_user),
    pid: int | None = None,
    protocol: Literal["tcp", "udp"] | None = None,
):
    try:
        connections = await asyncio.to_thread(psutil.net_connections, kind="inet")
    except psutil.AccessDenied:
        raise HTTPException(status_code=403, detail="Insufficient permissions to read connections")

    owners = set()
    for connection in connections:
        kind = _socket_protocol(connection)
        if kind and (protocol is None or kind == protocol) and connection.laddr.port == port:
            owners.add(connection.pid)
    if not owners:
        raise HTTPException(status_code=404, detail=f"No listening process found on port {port}")
    if len(owners) != 1 or None in owners or (pid is not None and pid not in owners):
        raise HTTPException(
            status_code=409,
            detail="The port owner changed or could not be identified. Refresh Apps.",
        )
    owner = owners.pop()
    assert owner is not None

    try:
        proc = psutil.Process(owner)
        pname = proc.name()
        proc.terminate()
        return ActionResponse(success=True, output=f"Sent SIGTERM to {pname} (PID {owner})")
    except psutil.NoSuchProcess:
        raise HTTPException(status_code=404, detail="Process no longer exists")
    except psutil.AccessDenied:
        raise HTTPException(status_code=403, detail="Permission denied — cannot kill this process")
