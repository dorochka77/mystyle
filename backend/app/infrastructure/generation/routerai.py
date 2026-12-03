"""RouterAI: видео по API в рублях. Документация: routerai.ru/docs, раздел «Генерация видео»."""

import base64
import binascii
import logging
import math
import secrets
import threading

import httpx

from app.domain.generation.execution import (
    VideoBusyError,
    VideoJob,
    VideoProviderError,
    VideoRejectedError,
    VideoRequest,
)
from app.domain.generation.models import PHOTO_ASPECT, VIDEO_ASPECT
from app.domain.generation.photo import MAX_PHOTO_BYTES, image_type

log = logging.getLogger(__name__)

BASE_URL = "https://routerai.ru/api/v1"
# Ролик больше 200 МБ не принимаем: для 15 с это заведомо сбой.
MAX_VIDEO_BYTES = 200 * 1024 * 1024
_TERMINAL_FAIL = {"failed", "cancelled", "expired"}


def _status(raw: str) -> str:
    if raw in _TERMINAL_FAIL:
        return "failed"
    if raw in ("pending", "in_progress", "completed"):
        return raw
    return "in_progress"


def _job(data: dict[str, object]) -> VideoJob:
    usage = data.get("usage")
    cost = 0
    if isinstance(usage, dict) and isinstance(usage.get("cost"), int | float):
        cost = math.ceil(float(usage["cost"]) * 100)
    err = data.get("error")
    return VideoJob(
        id=str(data["id"]),
        status=_status(str(data.get("status", ""))),
        cost_kopecks=cost,
        error=str(err)[:300] if err else None,
    )


# Картинку RouterAI отдаёт сразу в ответе. Держим её до скачивания в том же процессе:
# _submit сразу вызывает _poll, когда задача уже готова.
_PHOTOS: dict[str, tuple[bytes, int]] = {}
_PHOTOS_LOCK = threading.Lock()
PHOTO_PREFIX = "photo_"
# Nano Banana Pro рисует 2K-кадр до минуты; воркер даёт задаче 150 с.
PHOTO_TIMEOUT_S = 120.0


def _photo_bytes(payload: dict[str, object]) -> bytes:
    items = payload.get("data")
    first = items[0] if isinstance(items, list) and items else None
    encoded = first.get("b64_json") if isinstance(first, dict) else None
    if not isinstance(encoded, str) or not encoded:
        raise VideoRejectedError("no_image")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as e:
        raise VideoRejectedError("bad_image") from e
    if len(data) > MAX_PHOTO_BYTES or image_type(data) is None:
        raise VideoRejectedError("bad_image")
    return data


class RouterAIProvider:
    name = "routerai"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            base_url=BASE_URL, timeout=httpx.Timeout(30.0, connect=10.0)
        )
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def _photo(self, req: VideoRequest) -> VideoJob:
        """Фото: синхронный /images, фото клиента — референсы по порядку."""
        body: dict[str, object] = {
            "model": req.model,
            "prompt": req.prompt,
            "n": 1,
            "aspect_ratio": PHOTO_ASPECT,
            "output_format": "jpeg",
        }
        if req.resolution:
            body["resolution"] = req.resolution
        if req.images:
            body["input_references"] = [
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()},
                }
                for i in req.images
            ]
        try:
            r = self._client.post(
                "/images",
                json=body,
                headers=self._headers,
                timeout=httpx.Timeout(PHOTO_TIMEOUT_S, connect=10.0),
            )
        except httpx.HTTPError as e:
            raise VideoProviderError(type(e).__name__) from e
        if r.status_code == 429:
            raise VideoBusyError()
        if 400 <= r.status_code < 500:
            raise VideoRejectedError(f"{r.status_code}: {r.text[:200]}")
        if r.status_code >= 500:
            raise VideoProviderError(f"http {r.status_code}")
        payload = r.json()
        usage = payload.get("usage")
        cost = 0
        if isinstance(usage, dict) and isinstance(usage.get("cost"), int | float):
            cost = math.ceil(float(usage["cost"]) * 100)
        data = _photo_bytes(payload)
        job_id = PHOTO_PREFIX + secrets.token_hex(12)
        with _PHOTOS_LOCK:
            _PHOTOS[job_id] = (data, cost)
        return VideoJob(id=job_id, status="completed", cost_kopecks=cost)

    def submit(self, req: VideoRequest) -> VideoJob:
        if req.kind == "photo":
            return self._photo(req)
        images = [
            "data:image/jpeg;base64," + base64.b64encode(image).decode() for image in req.images
        ]
        if req.image_mode not in {"first_frame", "references"} or (
            req.image_mode == "first_frame" and len(images) > 2
        ):
            raise VideoRejectedError("invalid_photo_mode")
        body: dict[str, object] = {
            "model": req.model,
            "prompt": req.prompt,
            "duration": req.duration_s,
            "resolution": req.resolution,
            "aspect_ratio": VIDEO_ASPECT,
        }
        if not req.audio:
            body["generate_audio"] = False
        if req.reference_video_url and req.image_mode == "first_frame" and images:
            raise VideoRejectedError("reference_video_needs_references")
        references: list[dict[str, object]] = []
        if req.reference_video_url:
            references.append({"type": "video_url", "video_url": {"url": req.reference_video_url}})
        if images:
            if req.image_mode == "first_frame":
                # Фото 1 — первый кадр, фото 2 — последний.
                body["frame_images"] = [
                    {"type": "image_url", "image_url": {"url": image}, "frame_type": frame}
                    for image, frame in zip(images, ("first_frame", "last_frame"), strict=False)
                ]
            else:
                references += [
                    {"type": "image_url", "image_url": {"url": image}} for image in images
                ]
        if references:
            body["input_references"] = references
        try:
            r = self._client.post("/videos", json=body, headers=self._headers)
        except httpx.HTTPError as e:
            raise VideoProviderError(type(e).__name__) from e
        if r.status_code == 429:
            raise VideoBusyError()
        if 400 <= r.status_code < 500:
            raise VideoRejectedError(f"{r.status_code}: {r.text[:200]}")
        if r.status_code >= 500:
            raise VideoProviderError(f"http {r.status_code}")
        return _job(r.json())

    def get(self, job_id: str) -> VideoJob:
        if job_id.startswith(PHOTO_PREFIX):
            with _PHOTOS_LOCK:
                held = _PHOTOS.get(job_id)
            if held is None:
                # Процесс перезапустился до сохранения: картинка оплачена, но потеряна.
                return VideoJob(id=job_id, status="failed", error="photo_result_lost")
            return VideoJob(id=job_id, status="completed", cost_kopecks=held[1])
        try:
            r = self._client.get(f"/videos/{job_id}", headers=self._headers)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise VideoProviderError(type(e).__name__) from e
        return _job(r.json())

    def download(self, job_id: str) -> bytes:
        if job_id.startswith(PHOTO_PREFIX):
            with _PHOTOS_LOCK:
                held = _PHOTOS.pop(job_id, None)
            if held is None:
                raise VideoProviderError("photo_result_lost")
            return held[0]
        # Качаем только с домена RouterAI по id задачи: чужие ссылки из ответа не открываем.
        try:
            with self._client.stream(
                "GET", f"/videos/{job_id}/content", params={"index": 0}, headers=self._headers
            ) as r:
                r.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                for chunk in r.iter_bytes():
                    total += len(chunk)
                    if total > MAX_VIDEO_BYTES:
                        raise VideoProviderError("video_too_large")
                    chunks.append(chunk)
        except httpx.HTTPError as e:
            raise VideoProviderError(type(e).__name__) from e
        return b"".join(chunks)
