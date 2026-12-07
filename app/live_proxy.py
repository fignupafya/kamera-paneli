"""Canlı görüntünün panel üzerinden geçirilmesi.

go2rtc'nin kendi kimlik doğrulaması yoktur ve API'si yayın adreslerini (kamera şifreleriyle) gösterir.
Bu yüzden go2rtc yalnızca bu bilgisayara açıktır; tarayıcı canlı görüntüyü panelin şu uçlarından alır:
  * /api/live/video-rtc.js : go2rtc'nin oynatıcı kodu
  * /api/live/ws?src=<ad>  : oynatıcının WebSocket bağlantısı (görüntü ya da WebRTC el sıkışması)
Panel şifreliyse bu uçlar da şifrelidir (bkz. auth_web.AuthGuard). WebRTC görüntü verisi go2rtc'nin
medya portundan doğrudan akar, ama o bağlantı ancak bu WebSocket üzerinden kurulabilir.

Kameralar yalnızca biri izlerken rahatsız edilir: bağlanmadan hemen önce kayıtlı bilgiler doğrulanır,
izlenirken de belirli aralıklarla (main._watch, `app.state.viewers`). Yayın sırasında şifre değişirse:
  * go2rtc'nin kamera "şifre yanlış" derse yayın hemen durdurulur (her marka için),
  * yayın koparsa yeniden bağlanmadan önce bilgiler yeniden doğrulanır,
böylece go2rtc yanlış şifreyle tekrar tekrar bağlanıp kamerayı kilitlemez.
"""

from __future__ import annotations

import asyncio
import json
import re
import urllib.request
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

router = APIRouter(prefix="/api/live")

_player_js: dict[int, bytes] = {}  # go2rtc portu -> oynatıcı kodu

# go2rtc'nin hata mesajında kameranın bilgileri reddettiği anlaşılırsa (web/js/live.js ile aynı kural)
AUTH_ERROR = re.compile(r"\b401\b|unauthori[sz]ed|auth|wrong user|user/pass|password", re.IGNORECASE)
AUTH_PROBLEM = "Kamera kullanıcı adı/şifreyi kabul etmedi. Düzenle'den bilgileri kontrol edin."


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
    service = websocket.app.state.service
    camera = service.camera_for_stream(src)
    if camera is None:
        await websocket.close(code=4404)  # yalnızca panelde kayıtlı yayınlar
        return
    problem = await asyncio.to_thread(service.ensure_valid, camera.id)  # gerekirse kameraya sorulur
    await websocket.accept()
    if problem or src not in service.stream_table():
        # Oynatıcı bunu görünce yeniden bağlanmayı bırakır (web/js/live.js).
        await websocket.send_text(json.dumps({"type": "panel-stopped", "value": problem or ""}))
        await _close(websocket)
        return
    viewers = websocket.app.state.viewers
    viewers[camera.id] += 1
    upstream_url = f"ws://127.0.0.1:{websocket.app.state.streams.api_port}/api/ws?src={quote(src, safe='')}"
    try:
        async with connect(upstream_url, max_size=None, ping_interval=None) as upstream:
            if await _pipe(websocket, upstream, lambda error: _on_stream_error(service, camera.id, error)):
                service.mark_stale(camera.id)  # yayın izlenirken koptu: yeniden bağlanmadan önce doğrula
    except (OSError, ConnectionClosed):
        service.mark_stale(camera.id)
    finally:
        viewers[camera.id] -= 1
        if viewers[camera.id] <= 0:
            del viewers[camera.id]
        await _close(websocket)


def _on_stream_error(service, camera_id: str, error: str) -> None:
    if AUTH_ERROR.search(error):
        service.stop_stream(camera_id, AUTH_PROBLEM)  # aynı şifreyle bir daha denenmez
    else:
        service.mark_stale(camera_id)


async def _close(websocket: WebSocket) -> None:
    try:
        await websocket.close()
    except (RuntimeError, WebSocketDisconnect):
        pass  # tarayıcı zaten ayrıldı (sayfa değişti ya da kapandı)


async def _pipe(browser: WebSocket, upstream, on_error) -> bool:
    """İki yönlü aktarım; taraflardan biri kapanınca diğeri de kapanır.

    go2rtc'nin hata mesajları `on_error`a da iletilir. Yayın tarafı önce kapandıysa True döner.
    """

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
                error = _error_of(message)
                if error is not None:
                    await asyncio.to_thread(on_error, error)
                await browser.send_text(message)
            else:
                await browser.send_bytes(message)

    sending, receiving = asyncio.create_task(to_upstream()), asyncio.create_task(to_browser())
    done, pending = await asyncio.wait([sending, receiving], return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    for task in done:
        task.exception()  # beklenen kopmaları sessizce yut
    return receiving in done and sending not in done


def _error_of(message: str) -> str | None:
    if '"error"' not in message:
        return None
    try:
        data = json.loads(message)
    except ValueError:
        return None
    if isinstance(data, dict) and data.get("type") == "error":
        return str(data.get("value", ""))
    return None


def _same_origin(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    if not origin:
        return True  # tarayıcı dışı istemciler (ör. testler) Origin göndermez
    return urlsplit(origin).netloc == websocket.headers.get("host")
