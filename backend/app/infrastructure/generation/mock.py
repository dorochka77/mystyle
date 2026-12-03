"""Заглушка без денег: делает ролик из кадра клиента плавным наездом камеры через FFmpeg.

Нужна, пока оплата пробная: иначе любой мог бы бесплатно тратить деньги на настоящую генерацию.
"""

import io
import math
import secrets
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from app.domain.generation.execution import VideoJob, VideoProviderError, VideoRequest


def zoom_video(image_jpeg: bytes, duration_s: int, fps: int = 25) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.jpg", Path(d) / "out.mp4"
        src.write_bytes(image_jpeg)
        frames = duration_s * fps
        vf = (
            "scale=1440:2560,"
            f"zoompan=z='min(1+0.15*on/{frames},1.15)':d={frames}"
            ":x='iw/2-(iw/zoom/2)':y='ih*0.38-(ih/zoom*0.38)':s=720x1280"
            f":fps={fps},format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(src), "-vf", vf, "-frames:v", str(frames),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            "-movflags", "+faststart", str(out),
        ]  # fmt: skip
        try:
            subprocess.run(cmd, check=True, timeout=120, capture_output=True)  # noqa: S603 — аргументы наши, без shell
        except (OSError, subprocess.SubprocessError) as e:
            raise VideoProviderError("ffmpeg_failed") from e
        return out.read_bytes()


class MockVideoProvider:
    name = "mock"

    def __init__(self) -> None:
        self._jobs: dict[str, bytes] = {}

    def submit(self, req: VideoRequest) -> VideoJob:
        job_id = f"mock_{secrets.token_hex(8)}"
        # A labeled contact sheet makes every ordered input visible in the local mock.
        images = req.images
        if len(images) == 1:
            image = images[0]
        else:
            columns = max(1, math.ceil(math.sqrt(len(images))))
            rows = max(1, math.ceil(len(images) / columns))
            sheet = Image.new("RGB", (720, 1280), (35, 30, 25))
            for index, data in enumerate(images):
                with Image.open(io.BytesIO(data)) as source:
                    tile = ImageOps.contain(source.convert("RGB"), (720 // columns, 1280 // rows))
                    sheet.paste(
                        tile,
                        ((index % columns) * (720 // columns), (index // columns) * (1280 // rows)),
                    )
            output = io.BytesIO()
            sheet.save(output, "JPEG")
            image = output.getvalue()
        # Фото-шаблон: заглушка отдаёт сам лист с фото, без денег и без видео.
        self._jobs[job_id] = image if req.kind == "photo" else zoom_video(image, req.duration_s)
        return VideoJob(id=job_id, status="completed")

    def get(self, job_id: str) -> VideoJob:
        if job_id not in self._jobs:
            # Worker перезапустился и потерял ролик в памяти: честный сбой, задача перезапустится.
            return VideoJob(id=job_id, status="failed", error="mock_job_lost")
        return VideoJob(id=job_id, status="completed")

    def download(self, job_id: str) -> bytes:
        if job_id not in self._jobs:
            raise VideoProviderError("mock_job_lost")
        return self._jobs.pop(job_id)
