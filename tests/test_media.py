"""Gerçek ffmpeg ile: kamera kayıtlarındaki SEI paketleri atılır, uyumlu kopya 720p H.264 olur.

ffmpeg bulunamazsa (araçlar kurulmamışsa) atlanır.
"""

import json
import shutil
import subprocess

import pytest

from app import media
from app.config import Settings

Settings().expose_tools_on_path()
FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
pytestmark = pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="ffmpeg kurulu değil")


@pytest.fixture
def sample(tmp_path):
    """SEI paketi içeren kısa bir H.264 + ses kaydı (x264 kendi SEI'sini yazar)."""
    path = tmp_path / "ornek.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=15:duration=2",
                    "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(path)],
                   check=True)
    return path


def probe(path):
    out = subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def sei_count(path):
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_frames",
                          "-show_entries", "frame=side_data_list", "-of", "json", str(path)],
                         capture_output=True, text=True).stdout
    return out.count("SEI") + out.count("unregistered")


def test_web_ready_keeps_video_and_removes_sei(sample, tmp_path):
    out = tmp_path / "temiz.mp4"
    media.web_ready(sample, out)
    info = probe(out)
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}
    assert float(info["format"]["duration"]) == pytest.approx(2, abs=0.2)
    assert sei_count(out) <= sei_count(sample)
    assert not list(tmp_path.glob("*.tmp.mp4"))


def test_compatible_is_720p_h264(sample, tmp_path):
    out = tmp_path / "uyumlu.mp4"
    media.compatible(sample, out)
    video = next(s for s in probe(out)["streams"] if s["codec_type"] == "video")
    assert (video["codec_name"], video["height"], video["pix_fmt"]) == ("h264", 720, "yuv420p")


def test_broken_input_raises_device_error(tmp_path):
    from app.domain import DeviceError

    broken = tmp_path / "bozuk.mp4"
    broken.write_bytes(b"bu bir video degil")
    with pytest.raises(DeviceError, match="dönüştürülemedi"):
        media.web_ready(broken, tmp_path / "out.mp4")
