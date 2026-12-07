"""Canlı görüntünün panel üzerinden geçirilmesi.

go2rtc'nin kendi kimlik doğrulaması yoktur ve API'si yayın adreslerini (kamera şifreleriyle) gösterir.
Bu yüzden go2rtc yalnızca bu bilgisayara açıktır; tarayıcı canlı görüntüyü panelin şu uçlarından alır:
  * /api/live/video-rtc.js : go2rtc'nin oynatıcı kodu
  * /api/live/ws?src=<ad>  : oynatıcının WebSocket bağlantısı (görüntü ya da WebRTC el sıkışması)
Panel şifreliyse bu uçlar da şifrelidir (bkz. auth_web.AuthGuard). WebRTC görüntü verisi go2rtc'nin
medya portundan doğrudan akar, ama o bağlantı ancak bu WebSocket üzerinden kurulabilir.
"""

from __future__ import annotations

import asyncio
import urllib.request
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

router = APIRouter(prefix="/api/live")

_player_js: dict[int, bytes] = {}  # go2rtc portu -> oynatıcı kodu


@router.get("/video-rtc.js")
async def player_js(request: Request) -> Response:
    port = request.app.state.streams.api_port
    if port not in _player_js:
        try:
            _player_js[port] = await asyncio.to_thread(_download, f"http://127.0.0.1:{port}/video-rtc.js")
        except OSError as e:
            raise HTTPException(503, "Canlı görüntü sunucusu (go2rtc) cevap vermiyor.") from e
    return Response(_player_js[port], media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read()


@router.websocket("/ws")
async def live_socket(websocket: WebSocket, src: str) -> None:
    if not _same_origin(websocket):
        await websocket.close(code=4403)  # başka bir sitenin sayfası bu bağlantıyı açamaz
        return
    if src not in websocket.app.state.service.stream_table():
        await websocket.close(code=4404)  # yalnızca panelde kayıtlı yayınlar
        return
    await websocket.accept()
    upstream_url = f"ws://127.0.0.1:{websocket.app.state.streams.api_port}/api/ws?src={quote(src, safe='')}"
    try:
        async with connect(upstream_url, max_size=None, ping_interval=None) as upstream:
            await _pipe(websocket, upstream)
    except (OSError, ConnectionClosed):
        pass
    finally:
        try:
            await websocket.close()
        except (RuntimeError, WebSocketDisconnect):
            pass  # tarayıcı zaten ayrıldı (sayfa değişti ya da kapandı)


async def _pipe(browser: WebSocket, upstream) -> None:
    """İki yönlü aktarım; taraflardan biri kapanınca diğeri de kapanır."""

    async def to_upstream():
        while True:
            message = await browser.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") is not None:
                await upstream.send(message["text"])
            elif message.get("bytes") is not None:
                await upstream.send(message["bytes"])

    async def to_browser():
        async for message in upstream:
            if isinstance(message, str):
                await browser.send_text(message)
            else:
                await browser.send_bytes(message)

    tasks = [asyncio.create_task(to_upstream()), asyncio.create_task(to_browser())]
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    for task in done:
        task.exception()  # beklenen kopmaları sessizce yut


def _same_origin(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    if not origin:
        return True  # tarayıcı dışı istemciler (ör. testler) Origin göndermez
    return urlsplit(origin).netloc == websocket.headers.get("host")
