import socket

from app.streaming import Go2rtcServer


def make_server(tmp_path, port):
    return Go2rtcServer(binary=tmp_path / "yok.exe", config_path=tmp_path / "go2rtc.yaml",
                        listen_host="127.0.0.1", api_port=port, webrtc_port=8555)


def test_falls_back_to_free_port_when_preferred_is_taken(tmp_path):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        port = make_server(tmp_path, taken)._pick_api_port()
    assert port != taken and port > 0


def test_fallback_port_never_collides_with_go2rtc_own_ports(tmp_path, monkeypatch):
    import app.streaming as streaming

    offered = iter([8555, 8554, 40000])  # işletim sistemi önce çakışan portları verse bile

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def bind(self, address):
            self.port = next(offered)

        def getsockname(self):
            return ("127.0.0.1", self.port)

    monkeypatch.setattr(streaming, "_can_bind", lambda host, port: False)
    monkeypatch.setattr(streaming.socket, "socket", FakeSocket)
    assert make_server(tmp_path, 1984)._pick_api_port() == 40000


def test_keeps_preferred_port_when_free(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    assert make_server(tmp_path, free)._pick_api_port() == free


def test_apply_without_binary_writes_config_and_is_not_running(tmp_path):
    server = make_server(tmp_path, 1984)
    server.apply({"kamera-1": "rtsp://h/x"})
    assert (tmp_path / "go2rtc.yaml").exists()
    assert server.available is False and server.running is False


def test_apply_after_stop_does_nothing(tmp_path):
    # Panel kapanırken arka planda biten bir doğrulama go2rtc'yi yeniden açmamalı
    server = make_server(tmp_path, 1984)
    server.stop()
    server.apply({"kamera-1": "rtsp://h/x"})
    assert not (tmp_path / "go2rtc.yaml").exists()
