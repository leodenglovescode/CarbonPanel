import socket
import sys
from types import SimpleNamespace

import psutil
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import apps, disks, ws_logs
from app.models.site import Site
from app.services import site_service, smart


def test_nginx_list_tracks_enabled_target_and_keeps_other_site_types(tmp_path, monkeypatch):
    available = tmp_path / "sites-available"
    enabled = tmp_path / "sites-enabled"
    available.mkdir()
    enabled.mkdir()
    monkeypatch.setattr(site_service, "_NGINX_SITES_AVAILABLE", available)
    monkeypatch.setattr(site_service, "_NGINX_SITES_ENABLED", enabled)

    config = available / "shop.conf"
    config.write_text("server { listen 80; }")
    link = enabled / "alias.conf"
    link.symlink_to(config)
    imported = Site(id="shop", type="nginx", config_file_path=str(config))
    manual = Site(id="app", type="python", config_file_path=str(tmp_path / "missing"))
    sites = [imported, manual]

    assert site_service._visible_sites(sites) == sites
    link.unlink()
    assert site_service._visible_sites(sites) == [manual]
    link.symlink_to(config)
    assert site_service._visible_sites(sites) == sites
    config.unlink()
    assert site_service._visible_sites(sites) == [manual]


def test_unavailable_enabled_inventory_keeps_nginx_registrations(tmp_path, monkeypatch):
    monkeypatch.setattr(site_service, "_NGINX_SITES_AVAILABLE", tmp_path)
    monkeypatch.setattr(site_service, "_NGINX_SITES_ENABLED", tmp_path / "not-available")
    config = tmp_path / "test.conf"
    config.touch()
    sites = [Site(id="one", type="nginx", config_file_path=str(config))]
    assert site_service._visible_sites(sites) == sites


def _connection(address, port, sock_type, pid, *, remote=()):
    return SimpleNamespace(
        laddr=SimpleNamespace(ip=address, port=port),
        raddr=remote,
        status=psutil.CONN_LISTEN if sock_type == socket.SOCK_STREAM else psutil.CONN_NONE,
        type=sock_type,
        pid=pid,
    )


def test_app_inventory_retains_ipv4_ipv6_and_unconnected_udp(monkeypatch):
    sockets = [
        _connection("127.0.0.1", 53, socket.SOCK_DGRAM, 110),
        _connection("::1", 53, socket.SOCK_DGRAM, 110),
        _connection("0.0.0.0", 443, socket.SOCK_STREAM, 111),
        _connection("192.0.2.1", 443, socket.SOCK_STREAM, None),
        _connection("192.0.2.1", 60000, socket.SOCK_DGRAM, 115, remote=("192.0.2.2", 53)),
    ]
    monkeypatch.setattr(apps.psutil, "net_connections", lambda **kwargs: sockets)
    monkeypatch.setattr(apps, "_process_details", lambda pid: ("resolver", "dns", "resolver --up"))
    local, network = apps._get_listening_apps({53: "Resolver"})
    assert local.protocol == "udp"
    assert local.custom_label == "Resolver"
    assert local.binding_scope == "local"
    assert local.bound_addresses == ["127.0.0.1", "::1"]
    assert network.protocol == "tcp"
    assert network.binding_scope == "network"
    assert network.pid is None


@pytest.mark.asyncio
async def test_changed_port_owner_is_not_terminated(monkeypatch):
    socket_info = _connection("127.0.0.1", 80, socket.SOCK_STREAM, 234)
    monkeypatch.setattr(apps.psutil, "net_connections", lambda **kwargs: [socket_info])

    def unexpected_process(*args):
        pytest.fail("Must not terminate the replacement process")

    monkeypatch.setattr(apps.psutil, "Process", unexpected_process)
    with pytest.raises(HTTPException) as exc_info:
        await apps.kill_process(80, None, pid=123, protocol="tcp")
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_unmounted_drive_is_opt_in_and_exposes_cached_smart(monkeypatch):
    monkeypatch.setattr(disks.psutil, "disk_partitions", lambda **kwargs: [])
    reading = smart.SmartResult(device="/dev/sdz", health="FAILED", temperature_c=42)
    monkeypatch.setattr(smart, "get_cache", lambda: {reading.device: reading})
    assert await disks.list_disks(None) == []
    drive, = await disks.list_disks(None, include_unmounted=True)
    assert drive.device == reading.device
    assert not drive.mounted
    assert drive.smart.health == "FAILED"
    assert drive.smart.health_percentage is None


def test_log_errors_are_separate_from_streamed_lines(monkeypatch):
    from app.core.dependencies import WebSocketSession

    async def authenticate(ws):
        return WebSocketSession("test-user", "test-session", None)

    monkeypatch.setattr(ws_logs, "authenticate_ws", authenticate)
    monkeypatch.setattr(ws_logs, "is_allowed_ws_origin", lambda ws: True)
    monkeypatch.setitem(
        ws_logs._PRESET_SOURCES, "journalctl",
        [sys.executable, "-c", "import sys; print('line'); sys.exit('permission denied')"],
    )
    app = FastAPI()
    app.include_router(ws_logs.router)
    with TestClient(app).websocket_connect("/ws/logs") as stream:
        assert stream.receive_json() == {"type": "line", "text": "line"}
        assert stream.receive_json() == {"type": "error", "msg": "permission denied"}
