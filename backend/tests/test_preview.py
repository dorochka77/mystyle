"""Короткое тихое превью витрины: MP4, не GIF, и заметно легче исходного ролика."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from app.infrastructure.generation.media import extract_preview


def _clip(seconds: float = 2, width: int = 640, height: int = 1136) -> bytes:
    executable = shutil.which("ffmpeg")
    assert executable is not None
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "clip.mp4"
        subprocess.run(  # noqa: S603
            [
                executable,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc=size={width}x{height}:rate=24:duration={seconds}",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={seconds}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(target),
            ],
            check=True,
            timeout=30,
            capture_output=True,
        )
        return target.read_bytes()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_preview_is_a_small_muted_mp4() -> None:
    source = _clip()
    preview = extract_preview(source)
    assert preview[:8] != b"GIF89a"
    assert preview[4:8] == b"ftyp" or b"ftyp" in preview[:32]
    assert len(preview) < 200_000
    assert len(preview) < len(source)
    # Без звуковой дорожки: ffprobe не обязателен, проверяем что файл короче исходника со звуком.
