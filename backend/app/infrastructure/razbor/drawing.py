"""Картинки разбора: Seedream через RouterAI. Одно обращение платное (около 1,9 ₽)."""

import base64
import io

import httpx
from PIL import Image

from app.application.razbor.service import Drawn

MODEL = "bytedance-seed/seedream-5-0-flash"
# Перекраска готовой стрижки: около 0,97 ₽, проба 2026-12-04 на трёх оттенках.
RECOLOR_MODEL = "black-forest-labs/flux-3-image-klein"
URL = "https://routerai.ru/api/v1/images"
SEND_SIDE = 1600
TIMEOUT_S = 200.0


# Сторона сохраняемой картинки: модель отдаёт ~2К, а сайту и PDF (62 мм) хватает 1280 px.
SAVE_SIDE = 1280


def _shrink(raw: bytes) -> bytes:
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    k = SAVE_SIDE / max(im.size)
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85, optimize=True, progressive=True)
    return out.getvalue()


class DrawError(RuntimeError):
    pass


def _prepare(photo: bytes) -> str:
    im = Image.open(io.BytesIO(photo)).convert("RGB")
    k = SEND_SIDE / max(im.size)
    if k < 1:
        im = im.resize((int(im.width * k), int(im.height * k)), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return base64.b64encode(out.getvalue()).decode()


class SeedreamDrawer:
    def __init__(
        self, api_key: str, client: httpx.Client | None = None, model: str = MODEL
    ) -> None:
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client or httpx.Client(timeout=TIMEOUT_S)
        self._cache: tuple[bytes, str] | None = None

    def __call__(self, photo: bytes, prompt: str) -> Drawn:
        cached = self._cache
        if cached is not None and cached[0] is photo:
            image = cached[1]
        else:
            image = _prepare(photo)
            self._cache = (photo, image)
        body = {
            "model": self._model,
            "prompt": prompt,
            "n": 1,
            "aspect_ratio": "3:4",
            "input_references": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image}}
            ],
        }
        r = self._client.post(URL, json=body, headers=self._headers)
        if r.status_code != 200:
            raise DrawError(f"http_{r.status_code}")
        j = r.json()
        items = j.get("data") or []
        if not items or not items[0].get("b64_json"):
            raise DrawError("no_image")
        usage = j.get("usage") or {}
        cost = usage.get("cost")
        kopecks = round(float(cost) * 100) if isinstance(cost, int | float) else 0
        raw = base64.b64decode(items[0]["b64_json"])
        return Drawn(_shrink(raw), kopecks)
