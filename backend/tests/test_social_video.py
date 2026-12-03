"""Ролики для сайта и соцсетей: 1080×1920, 30 к/с, без сырого формата модели."""

import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import pytest

from app.infrastructure.generation.media import (
    SOCIAL_H,
    SOCIAL_VIDEO_FPS,
    SOCIAL_W,
    is_social_ready,
    normalize_social_video,
    social_output_duration,
)


def _clip(
    seconds: float = 2,
    width: int = 1088,
    height: int = 1920,
    fps: int = 24,
    audio: bool = True,
) -> bytes:
    executable = shutil.which("ffmpeg")
    assert executable is not None
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "clip.mp4"
        cmd = [
            executable,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={width}x{height}:rate={fps}:duration={seconds}",
        ]
        if audio:
            cmd += [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={seconds}",
                "-c:a",
                "aac",
            ]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", str(target)]
        subprocess.run(cmd, check=True, timeout=30, capture_output=True)  # noqa: S603
        return target.read_bytes()


def _probe(data: bytes) -> dict:
    executable = shutil.which("ffprobe")
    assert executable is not None
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        Path(f.name).write_bytes(data)
        return json.loads(
            subprocess.check_output(  # noqa: S603
                [
                    executable,
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type,codec_name,width,height,avg_frame_rate,pix_fmt,sample_rate,channels",
                    "-of",
                    "json",
                    f.name,
                ]
            )
        )


def _boxes(data: bytes) -> list[str]:
    off, types = 0, []
    while off + 8 <= len(data):
        size = struct.unpack(">I", data[off : off + 4])[0]
        typ = data[off + 4 : off + 8].decode("ascii", "replace")
        types.append(typ)
        if size == 1:
            size = struct.unpack(">Q", data[off + 8 : off + 16])[0]
        elif size == 0:
            break
        if size < 8:
            break
        off += size
    return types


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_imagine_frame_is_normalized_for_social() -> None:
    source = _clip(width=1088, height=1920, fps=24)
    assert not is_social_ready(source)
    out = normalize_social_video(source)
    assert is_social_ready(out)
    info = _probe(out)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert video["width"] == SOCIAL_W
    assert video["height"] == SOCIAL_H
    assert video["avg_frame_rate"] == f"{SOCIAL_VIDEO_FPS}/1"
    assert video["codec_name"] == "h264"
    assert audio["codec_name"] == "aac"
    types = _boxes(out)
    assert types.index("moov") < types.index("mdat")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_low_res_clip_is_scaled_to_1080p() -> None:
    source = _clip(width=360, height=640, fps=24)
    out = normalize_social_video(source)
    info = _probe(out)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (SOCIAL_W, SOCIAL_H)
    assert is_social_ready(out)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_already_ready_clip_is_left_untouched() -> None:
    ready = normalize_social_video(_clip(width=1088, height=1920, fps=24))
    assert is_social_ready(ready)
    again = normalize_social_video(ready)
    assert again == ready


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_silent_clip_gets_aac_track() -> None:
    source = _clip(audio=False)
    out = normalize_social_video(source)
    audio = [s for s in _probe(out)["streams"] if s["codec_type"] == "audio"]
    assert len(audio) == 1
    assert audio[0]["codec_name"] == "aac"
    assert is_social_ready(out)


def test_social_output_duration_snaps_near_integer_seconds() -> None:
    assert social_output_duration(8.0333) == 8.0
    assert social_output_duration(6.0) == 6.0
    assert social_output_duration(2.0) == 2.0
    assert social_output_duration(7.9) == pytest.approx(237 / 30)


def _broken_editlist_clip() -> bytes:
    """Ролик как после старого конвейера: -use_editlist 0 ломает тайминг."""
    executable = shutil.which("ffmpeg")
    assert executable is not None
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "broken.mp4"
        subprocess.run(  # noqa: S603
            [
                executable,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=1080x1920:rate=30:duration=2",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=2",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "20",
                "-profile:v",
                "high",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-r",
                "30",
                "-fps_mode",
                "cfr",
                "-movflags",
                "+faststart",
                "-use_editlist",
                "0",
                "-t",
                "2",
                str(target),
            ],
            check=True,
            timeout=30,
            capture_output=True,
        )
        return target.read_bytes()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_editlist_zero_clip_is_reencoded_in_sync() -> None:
    source = _broken_editlist_clip()
    assert not is_social_ready(source)
    out = normalize_social_video(source)
    assert is_social_ready(out)
    info = _probe_timing(out)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert video["avg_frame_rate"] == f"{SOCIAL_VIDEO_FPS}/1"
    assert video["has_b_frames"] == 0
    assert float(video["start_time"]) == pytest.approx(0, abs=0.001)
    assert float(audio["start_time"]) == pytest.approx(0, abs=0.001)
    assert float(video["duration"]) == pytest.approx(2.0, abs=0.02)
    assert float(audio["duration"]) == pytest.approx(float(video["duration"]), abs=0.02)


def _probe_timing(data: bytes) -> dict:
    executable = shutil.which("ffprobe")
    assert executable is not None
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        Path(f.name).write_bytes(data)
        return json.loads(
            subprocess.check_output(  # noqa: S603
                [
                    executable,
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type,avg_frame_rate,start_time,duration,has_b_frames",
                    "-show_entries",
                    "format=duration,start_time",
                    "-of",
                    "json",
                    f.name,
                ]
            )
        )


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")
def test_bannered_clip_stays_social_ready() -> None:
    from app.infrastructure.generation.media import SocialBanner

    ready = normalize_social_video(_clip(width=1088, height=1920, fps=24))
    out = SocialBanner()(ready)
    assert is_social_ready(out)
    info = _probe_timing(out)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert float(video["duration"]) == pytest.approx(float(audio["duration"]), abs=0.02)
    assert float(video["start_time"]) == pytest.approx(0, abs=0.001)
