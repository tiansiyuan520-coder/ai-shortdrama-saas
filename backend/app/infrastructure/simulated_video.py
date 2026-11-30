from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SimulatedVideoFixture:
    data: bytes
    mime_type: str
    output_format: str
    width: int
    height: int
    duration_ms: int
    fps: int
    audio_enabled: bool
    sha256: str
    source_url: str
    license: str


FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "mdn-cc0-flower.mp4"
FIXTURE_SHA256 = "0cd83d944a6ca7822b4a8306cecc60a36e859b041f6702c6a1ad9ead78924451"
FIXTURE_SOURCE_URL = "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"
FIXTURE_MAX_BYTES = 5 * 1024 * 1024


def load_simulated_video_fixture() -> SimulatedVideoFixture:
    if not FIXTURE_PATH.is_file():
        raise FileNotFoundError("模拟视频 fixture 不存在")
    data = FIXTURE_PATH.read_bytes()
    if not data or len(data) > FIXTURE_MAX_BYTES:
        raise ValueError("模拟视频 fixture 大小非法")
    if data[4:8] != b"ftyp" or b"moov" not in data[:8192] or b"mdat" not in data:
        raise ValueError("模拟视频 fixture 不是受支持的 MP4")
    sha256 = hashlib.sha256(data).hexdigest()
    if sha256 != FIXTURE_SHA256:
        raise ValueError("模拟视频 fixture 摘要与登记值不一致")
    return SimulatedVideoFixture(
        data=data,
        mime_type="video/mp4",
        output_format="mp4",
        width=960,
        height=540,
        duration_ms=5055,
        fps=30,
        audio_enabled=True,
        sha256=sha256,
        source_url=FIXTURE_SOURCE_URL,
        license="CC0",
    )
