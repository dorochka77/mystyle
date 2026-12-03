"""Проверка готового ролика через ffprobe до выдачи клиенту."""

import hashlib
import io
import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from app.domain.generation.execution import InvalidVideoError as InvalidVideoError


def probe_duration(data: bytes) -> float:
    """Длительность ролика в секундах. Бросает InvalidVideoError, если это не видео."""
    if len(data) < 1024:
        raise InvalidVideoError("too_small")
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        Path(f.name).write_bytes(data)
        cmd = [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_type,width,height:format=duration",
            "-of", "json", f.name,
        ]  # fmt: skip
        try:
            r = subprocess.run(cmd, check=True, timeout=30, capture_output=True)  # noqa: S603
            info = json.loads(r.stdout)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            raise InvalidVideoError("probe_failed") from e
    streams = info.get("streams") or []
    if not streams or streams[0].get("codec_type") != "video":
        raise InvalidVideoError("no_video_stream")
    try:
        return float(info["format"]["duration"])
    except (KeyError, TypeError, ValueError) as e:
        raise InvalidVideoError("no_duration") from e


def extract_preview(data: bytes) -> bytes:
    """Короткое тихое превью для витрины: до 8 с, 480 px по ширине, H.264 без звука."""
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise InvalidVideoError("ffmpeg_missing")
    with tempfile.TemporaryDirectory() as tmp:
        source, target = Path(tmp) / "in.mp4", Path(tmp) / "out.mp4"
        source.write_bytes(data)
        try:
            subprocess.run(  # noqa: S603
                [
                    executable,
                    "-v",
                    "error",
                    "-t",
                    "8",
                    "-i",
                    str(source),
                    "-an",
                    "-vf",
                    "scale=480:-2:flags=lanczos,fps=24,format=yuv420p",
                    "-c:v",
                    "libx264",
                    "-profile:v",
                    "baseline",
                    "-level",
                    "3.0",
                    "-preset",
                    "fast",
                    "-crf",
                    "28",
                    "-maxrate",
                    "400k",
                    "-bufsize",
                    "800k",
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
                check=True,
                timeout=60,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise InvalidVideoError("preview_failed") from error
        if not target.exists() or not target.stat().st_size:
            raise InvalidVideoError("preview_missing")
        return target.read_bytes()


def extract_poster(data: bytes) -> bytes:
    """Превью шаблона: кадр из готового видео, а не исходное фото."""
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise InvalidVideoError("ffmpeg_missing")
    with tempfile.NamedTemporaryFile(suffix=".mp4") as source:
        source.write(data)
        source.flush()
        try:
            result = subprocess.run(  # noqa: S603
                [
                    executable,
                    "-v",
                    "error",
                    "-i",
                    source.name,
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-c:v",
                    "mjpeg",
                    "pipe:1",
                ],
                check=True,
                timeout=30,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise InvalidVideoError("cover_failed") from error
    if not result.stdout:
        raise InvalidVideoError("cover_missing")
    return result.stdout


# Ролик или фото для соцсетей: баннер сайта вверху кадра.
# Баннер есть только в этом выгружаемом файле; пример на сайте и в заказах остаётся чистым.
SOCIAL_W, SOCIAL_H = 1080, 1920
SOCIAL_BANNER = Path(__file__).resolve().parent / "assets" / "social_banner.webm"
# Небольшой отступ от верхнего края, не вплотную: под баннером лучше видно кадр.
SOCIAL_BANNER_TOP = 56
# Вертикальнее 2:3 — обрезаем до 9:16 без полей; иначе — целиком на размытом фоне.
SOCIAL_COVER_MIN_RATIO = 1.5


def _probe_size(path: Path) -> tuple[int, int]:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "json", str(path),
    ]  # fmt: skip
    try:
        r = subprocess.run(cmd, check=True, timeout=30, capture_output=True)  # noqa: S603
        stream = json.loads(r.stdout)["streams"][0]
        return int(stream["width"]), int(stream["height"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as e:
        raise InvalidVideoError("probe_failed") from e


def social_layout(width: int, height: int) -> str:
    """Граф ffmpeg: видео [0:v] → полноэкранный кадр 1080×1920 [v]."""
    w, h = SOCIAL_W, SOCIAL_H
    if height / width >= SOCIAL_COVER_MIN_RATIO:
        return f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1[v]"
    return (
        f"[0:v]split[bg][fg];"
        f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
        f"boxblur=30:2,eq=brightness=-0.12[blur];"
        f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[main];"
        f"[blur][main]overlay=(W-w)/2:(H-h)/2,setsar=1[v]"
    )


# Формат ролика для сайта и выгрузки в Instagram / TikTok.
SOCIAL_VIDEO_FPS = 30
SOCIAL_VIDEO_GOP = 15
# Вместе с параметрами кодирования: смена версии сбрасывает кэш баннеров.
SOCIAL_ENCODE_VERSION = "social-v2"


def social_encode_args() -> list[str]:
    """Общие флаги H.264/AAC для ролика, который уходит в соцсети.

    Стандартный AAC elst (пропуск priming) оставляем: флаг -use_editlist 0
    сдвигает картинку относительно звука, и Instagram такой файл отклоняет.
    """
    gop = str(SOCIAL_VIDEO_GOP)
    fps = str(SOCIAL_VIDEO_FPS)
    return [
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-profile:v",
        "high",
        "-level:v",
        "4.1",
        "-pix_fmt",
        "yuv420p",
        "-bf",
        "0",
        "-g",
        gop,
        "-keyint_min",
        gop,
        "-sc_threshold",
        "0",
        "-x264-params",
        f"keyint={gop}:min-keyint={gop}:scenecut=0:closed-gop=1:bframes=0",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-r",
        fps,
        "-fps_mode",
        "cfr",
        "-video_track_timescale",
        fps,
        "-movflags",
        "+faststart",
    ]


def social_output_duration(seconds: float) -> float:
    """Длительность, точно кратная кадру 1/30 и удобно представимая в шкале 1000."""
    if seconds <= 0:
        return 1 / SOCIAL_VIDEO_FPS
    nearest_int = round(seconds)
    # 241 кадр при 30 к/с = 8.033… с: шкале трека 1000 это не целое, обрезаем до 8.000.
    if nearest_int >= 1 and abs(seconds - nearest_int) <= 2 / SOCIAL_VIDEO_FPS + 1e-6:
        return float(nearest_int)
    frames = max(1, round(seconds * SOCIAL_VIDEO_FPS))
    return frames / SOCIAL_VIDEO_FPS


def _mp4_top_boxes(data: bytes) -> list[tuple[str, int, int]]:
    """Верхние боксы MP4: тип, смещение, размер."""
    off = 0
    boxes: list[tuple[str, int, int]] = []
    n = len(data)
    while off + 8 <= n:
        size = struct.unpack(">I", data[off : off + 4])[0]
        typ = data[off + 4 : off + 8].decode("ascii", "replace")
        hdr = 8
        if size == 1:
            if off + 16 > n:
                break
            size = struct.unpack(">Q", data[off + 8 : off + 16])[0]
            hdr = 16
        elif size == 0:
            size = n - off
        if size < hdr:
            break
        boxes.append((typ, off, size))
        off += size
    return boxes


def _moov_before_mdat(data: bytes) -> bool:
    types = [typ for typ, _, _ in _mp4_top_boxes(data)]
    if "moov" not in types or "mdat" not in types:
        return False
    return types.index("moov") < types.index("mdat")


def _has_audio_stream(path: Path) -> bool:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type", "-of", "json", str(path),
    ]  # fmt: skip
    try:
        r = subprocess.run(cmd, check=True, timeout=30, capture_output=True)  # noqa: S603
        streams = json.loads(r.stdout).get("streams") or []
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return bool(streams)


def _near_zero(value: object, eps: float = 0.001) -> bool:
    try:
        return abs(float(value or 0)) <= eps  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def _positive_duration(value: object) -> float | None:
    try:
        duration = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if duration <= 0:
        return None
    return duration


def is_social_ready(data: bytes) -> bool:
    """Уже 1080×1920, 30/1 к/с, H.264 без B-кадров, AAC, moov в начале, дорожки синхронны.

    Обычный AAC elst (media_time=1024) допустим: его используют телефоны и Instagram.
    """
    if len(data) < 1024 or not _moov_before_mdat(data):
        return False
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        Path(f.name).write_bytes(data)
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,avg_frame_rate,"
            "pix_fmt,sample_rate,channels,start_time,duration,has_b_frames",
            "-show_entries",
            "format=duration,start_time",
            "-of", "json", f.name,
        ]  # fmt: skip
        try:
            r = subprocess.run(cmd, check=True, timeout=30, capture_output=True)  # noqa: S603
            info = json.loads(r.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            return False
    streams = info.get("streams") or []
    video = [s for s in streams if s.get("codec_type") == "video"]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    other = [s for s in streams if s.get("codec_type") not in {"video", "audio"}]
    if len(video) != 1 or other or len(streams) > 2:
        return False
    v = video[0]
    if v.get("codec_name") != "h264" or v.get("pix_fmt") != "yuv420p":
        return False
    if int(v.get("width") or 0) != SOCIAL_W or int(v.get("height") or 0) != SOCIAL_H:
        return False
    if (v.get("avg_frame_rate") or "") != f"{SOCIAL_VIDEO_FPS}/1":
        return False
    if int(v.get("has_b_frames") or 0) != 0:
        return False
    if not _near_zero(v.get("start_time")):
        return False
    video_duration = _positive_duration(v.get("duration"))
    if video_duration is None:
        return False
    fmt = info.get("format") or {}
    if not _near_zero(fmt.get("start_time")):
        return False
    format_duration = _positive_duration(fmt.get("duration"))
    if format_duration is None or abs(format_duration - video_duration) > 0.02:
        return False
    if audio:
        a = audio[0]
        if a.get("codec_name") != "aac":
            return False
        if int(a.get("sample_rate") or 0) != 48000 or int(a.get("channels") or 0) != 2:
            return False
        if not _near_zero(a.get("start_time")):
            return False
        audio_duration = _positive_duration(a.get("duration"))
        if audio_duration is None or abs(audio_duration - video_duration) > 0.02:
            return False
    return True


def normalize_social_video(data: bytes) -> bytes:
    """Приводит ролик к формату соцсетей. Если уже подходит — не перекодирует."""
    duration = social_output_duration(probe_duration(data))
    if is_social_ready(data):
        return data
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise InvalidVideoError("ffmpeg_missing")
    audio_filter = (
        "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS"
    )
    with tempfile.TemporaryDirectory() as tmp:
        source, target = Path(tmp) / "in.mp4", Path(tmp) / "out.mp4"
        source.write_bytes(data)
        width, height = _probe_size(source)
        graph = (
            f"{social_layout(width, height)};"
            f"[v]setpts=PTS-STARTPTS,fps={SOCIAL_VIDEO_FPS},format=yuv420p[out]"
        )
        cmd = [executable, "-v", "error"]
        if _has_audio_stream(source):
            cmd += [
                "-i",
                str(source),
                "-filter_complex",
                graph,
                "-map",
                "[out]",
                "-map",
                "0:a:0",
                "-af",
                audio_filter,
            ]
        else:
            cmd += [
                "-i",
                str(source),
                "-f",
                "lavfi",
                "-t",
                f"{duration + 0.25:.3f}",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-filter_complex",
                graph,
                "-map",
                "[out]",
                "-map",
                "1:a:0",
                "-af",
                audio_filter,
            ]
        cmd += social_encode_args()
        cmd += ["-t", f"{duration:.3f}"]
        cmd.append(str(target))
        try:
            subprocess.run(cmd, check=True, timeout=180, capture_output=True)  # noqa: S603
        except (OSError, subprocess.SubprocessError) as error:
            raise InvalidVideoError("normalize_failed") from error
        if not target.exists() or not target.stat().st_size:
            raise InvalidVideoError("normalize_missing")
        return target.read_bytes()


class SocialBanner:
    """Наклейка баннера сайта на ролик или фото. Механика ffmpeg и Pillow, без нейросетей."""

    def __init__(self, banner: Path = SOCIAL_BANNER) -> None:
        self.banner = banner
        # Версия зависит и от файла баннера, и от его места: сменили место — ролики пересоберутся.
        digest = hashlib.sha256(banner.read_bytes())
        digest.update(f"top:{SOCIAL_BANNER_TOP}".encode())
        digest.update(f"encode:{SOCIAL_ENCODE_VERSION}".encode())
        self.version = digest.hexdigest()[:12]

    def __call__(self, data: bytes) -> bytes:
        duration = social_output_duration(probe_duration(data))
        executable = shutil.which("ffmpeg")
        if executable is None:
            raise InvalidVideoError("ffmpeg_missing")
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "in.mp4", Path(tmp) / "out.mp4"
            source.write_bytes(data)
            width, height = _probe_size(source)
            graph = (
                f"{social_layout(width, height)};"
                "[1:v]format=yuva420p,fade=in:st=0:d=0.6:alpha=1[b];"
                f"[v][b]overlay=(W-w)/2:{SOCIAL_BANNER_TOP}:shortest=1:format=auto,"
                "format=yuv420p[out]"
            )
            try:
                subprocess.run(  # noqa: S603
                    [executable, "-v", "error", "-i", str(source),
                     # libvpx-vp9 читает прозрачность; встроенный декодер VP9 её теряет.
                     "-stream_loop", "-1", "-c:v", "libvpx-vp9", "-i", str(self.banner),
                     "-filter_complex", graph, "-map", "[out]", "-map", "0:a:0?",
                     "-af",
                     "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS",
                     *social_encode_args(), "-t", f"{duration:.3f}", str(target)],
                    check=True,
                    timeout=600,
                    capture_output=True,
                )  # fmt: skip
            except (OSError, subprocess.SubprocessError) as error:
                raise InvalidVideoError("social_render_failed") from error
            if not target.exists() or not target.stat().st_size:
                raise InvalidVideoError("social_missing")
            return target.read_bytes()

    def _banner_still(self, tmp: Path) -> Path:
        """Один кадр баннера с прозрачностью: после появления, без подмигивания."""
        executable = shutil.which("ffmpeg")
        if executable is None:
            raise InvalidVideoError("ffmpeg_missing")
        target = tmp / "banner.png"
        try:
            subprocess.run(  # noqa: S603
                [executable, "-v", "error", "-ss", "1",
                 "-c:v", "libvpx-vp9", "-i", str(self.banner),
                 "-frames:v", "1", "-pix_fmt", "rgba", str(target)],
                check=True,
                timeout=30,
                capture_output=True,
            )  # fmt: skip
        except (OSError, subprocess.SubprocessError) as error:
            raise InvalidVideoError("social_render_failed") from error
        if not target.exists() or not target.stat().st_size:
            raise InvalidVideoError("social_missing")
        return target

    def image(self, data: bytes) -> bytes:
        """Фото примера с баннером сверху: то же место, что у видео, результат — JPEG."""
        try:
            loaded = Image.open(io.BytesIO(data))
            loaded.load()
        except (OSError, ValueError) as error:
            raise InvalidVideoError("probe_failed") from error
        photo = loaded.convert("RGBA")
        if photo.width != SOCIAL_W:
            height = max(1, round(photo.height * SOCIAL_W / photo.width))
            photo = photo.resize((SOCIAL_W, height), Image.Resampling.LANCZOS)
        with tempfile.TemporaryDirectory() as tmp:
            banner = Image.open(self._banner_still(Path(tmp))).convert("RGBA")
            banner.load()
            banner = banner.copy()
        if banner.width != SOCIAL_W:
            bh = max(1, round(banner.height * SOCIAL_W / banner.width))
            banner = banner.resize((SOCIAL_W, bh), Image.Resampling.LANCZOS)
        layer = Image.new("RGBA", photo.size, (0, 0, 0, 0))
        left = (photo.width - banner.width) // 2
        layer.paste(banner, (left, SOCIAL_BANNER_TOP), banner)
        out = Image.alpha_composite(photo, layer).convert("RGB")
        buf = io.BytesIO()
        out.save(buf, "JPEG", quality=92, optimize=True)
        return buf.getvalue()
