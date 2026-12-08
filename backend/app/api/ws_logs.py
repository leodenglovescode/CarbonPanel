import asyncio
import json
import os

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.dependencies import authenticate_ws, is_allowed_ws_origin, run_websocket_stream

router = APIRouter(tags=["websocket"])

_PRESET_SOURCES: dict[str, list[str]] = {
    "syslog":   ["tail", "-n", "100", "-f", "/var/log/syslog"],
    "auth":     ["tail", "-n", "100", "-f", "/var/log/auth.log"],
    "kern":     ["tail", "-n", "100", "-f", "/var/log/kern.log"],
    "journalctl": ["journalctl", "-q", "-n", "100", "-f", "--no-pager", "--output=short-iso"],
}

_MAX_CUSTOM_PATH_LEN = 256


_ALLOWED_LOG_ROOT = "/var/log"  # matches the log-viewer UI's own "/var/log/..." hint


def _resolve_source(source: str) -> list[str] | None:
    if source in _PRESET_SOURCES:
        return _PRESET_SOURCES[source]
    # Custom absolute file path — must resolve under /var/log, not just look
    # like an absolute path (a bare ".." check doesn't stop e.g. symlinks or
    # already-absolute sensitive paths like /etc/shadow).
    if source.startswith("/") and len(source) <= _MAX_CUSTOM_PATH_LEN:
        resolved = os.path.realpath(source)
        if resolved == _ALLOWED_LOG_ROOT or resolved.startswith(_ALLOWED_LOG_ROOT + os.sep):
            if os.path.isfile(resolved):
                return ["tail", "-n", "100", "-f", resolved]
    return None


@router.websocket("/ws/logs")
async def logs_ws(ws: WebSocket, source: str = "journalctl"):
    if not is_allowed_ws_origin(ws):
        await ws.close(code=4003)
        return

    # authenticate_ws enforces device revocation; the hand-rolled decode this
    # replaced checked only signature and scope, so a revoked session kept
    # streaming /var/log/auth.log until its token expired.
    session = await authenticate_ws(ws)
    if session is None:
        await ws.close(code=4001)
        return
    await run_websocket_stream(ws, session, _stream_logs(ws, source))


async def _stream_logs(ws: WebSocket, source: str) -> None:
    cmd = _resolve_source(source)
    if cmd is None:
        await ws.accept()
        await ws.send_text(json.dumps({"type": "error", "msg": f"Unknown source: {source}"}))
        await ws.close()
        return

    await ws.accept()

    async def send_error(message: str) -> None:
        await ws.send_json({"type": "error", "msg": message})

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        await send_error(str(exc))
        await ws.close()
        return

    async def read_lines() -> None:
        assert proc.stdout is not None
        async for raw in proc.stdout:
            try:
                await ws.send_json({
                    "type": "line", "text": raw.decode(errors="replace").rstrip("\n"),
                })
            except (WebSocketDisconnect, OSError):
                return

    async def read_errors() -> str:
        assert proc.stderr is not None
        detail = bytearray()
        while chunk := await proc.stderr.read(4096):
            detail.extend(chunk[:max(0, 4096 - len(detail))])
        return detail.decode(errors="replace").strip()

    async def wait_disconnect() -> None:
        while True:
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=5)
            except TimeoutError:
                continue
            except WebSocketDisconnect:
                return

    lines = asyncio.create_task(read_lines())
    errors = asyncio.create_task(read_errors())

    async def stream_logs() -> None:
        _, detail = await asyncio.gather(lines, errors)
        await proc.wait()
        if proc.returncode:
            await send_error(detail or f"{cmd[0]} exited with status {proc.returncode}.")

    stream = asyncio.create_task(stream_logs())
    disconnect = asyncio.create_task(wait_disconnect())
    try:
        done, _ = await asyncio.wait((stream, disconnect), return_when=asyncio.FIRST_COMPLETED)
        if stream in done:
            await stream
    except (WebSocketDisconnect, OSError, ValueError):
        pass
    finally:
        for task in (stream, disconnect, lines, errors):
            task.cancel()
        await asyncio.gather(stream, disconnect, lines, errors, return_exceptions=True)
        if proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.communicate(), timeout=3)
            except TimeoutError:
                proc.kill()
                await proc.communicate()
            except ProcessLookupError:
                await proc.communicate()
        try:
            await ws.close()
        except (RuntimeError, WebSocketDisconnect):
            pass
