"""Только публичный бесплатный GET каталога. Не создаёт задач генерации.

Берём из каталога все видеомодели и модели картинок с их возможностями и прайсом как есть;
какие из них годятся для товара, решает VideoModel.suitable().
"""

from functools import lru_cache
from time import monotonic
from typing import Any

import httpx
from pydantic import ValidationError

from app.domain.errors import UnavailableError
from app.domain.generation.models import PriceRow, VideoModel
from app.infrastructure.generation.routerai import BASE_URL

CACHE_SECONDS = 900


def _flag(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _price_rows(raw: dict[str, Any]) -> tuple[PriceRow, ...]:
    """Весь прайс модели как есть, чтобы в админке было видно и доплаты, и токены."""
    rows: list[PriceRow] = []
    for item in [*(raw.get("video_pricing") or []), *(raw.get("image_pricing") or [])]:
        if not isinstance(item, dict):
            continue
        price, unit = item.get("price"), item.get("unit")
        if not isinstance(price, int | float) or not isinstance(unit, str):
            continue
        variant, resolution = item.get("variant"), item.get("resolution")
        rows.append(
            PriceRow(
                unit=unit,
                variant=variant if isinstance(variant, str) else None,
                resolution=resolution if isinstance(resolution, str) else None,
                price=float(price),
            )
        )
    pricing = raw.get("pricing")
    base = pricing.get("seconds") if isinstance(pricing, dict) else None
    if not rows and isinstance(base, int | float) and base > 0:
        rows.append(PriceRow(unit="second", price=float(base)))
    return tuple(rows)


def _strings(value: object) -> tuple[str, ...]:
    return tuple(v for v in value if isinstance(v, str)) if isinstance(value, list) else ()


def parse_models(payload: object) -> tuple[VideoModel, ...]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise UnavailableError("model_catalog_unavailable")
    result: list[VideoModel] = []
    seen: set[str] = set()
    for raw in payload["data"]:
        if not isinstance(raw, dict):
            continue
        architecture = raw.get("architecture")
        if not isinstance(architecture, dict):
            continue
        output = architecture.get("output_modalities")
        if not isinstance(output, list):
            continue
        kind = "video" if "video" in output else "photo" if "image" in output else None
        if kind is None:
            continue
        inputs = architecture.get("input_modalities") or []
        identifier, name = raw.get("id"), raw.get("name")
        if not isinstance(identifier, str) or not isinstance(name, str):
            continue
        rows = _price_rows(raw)
        try:
            if kind == "video":
                model = VideoModel(
                    id=identifier,
                    name=name,
                    kind="video",
                    durations=tuple(d for d in raw.get("supported_durations") or [] if d != -1),
                    resolutions=_strings(raw.get("supported_resolutions")),
                    aspect_ratios=_strings(raw.get("supported_aspect_ratios")),
                    frame_types=tuple(raw.get("supported_frame_images") or []),
                    supports_text="text" in inputs,
                    supports_references=raw.get("supports_reference_images") is True,
                    max_image_references=raw.get("max_image_references"),
                    supports_video_input="video" in inputs,
                    supports_audio_input="audio" in inputs,
                    frames_exclusive_with_references=raw.get("frames_exclusive_with_references")
                    is True,
                    video_input_billed=raw.get("video_input_billed") is True,
                    generates_audio=_flag(raw.get("generate_audio")),
                    silenceable=any(r.variant == "without_audio" for r in rows),
                    supports_seed=_flag(raw.get("seed")),
                    supported_parameters=_strings(raw.get("supported_parameters")),
                    price_rows=rows,
                    description=str(raw.get("description") or "")[:1200],
                )
            else:
                model = VideoModel(
                    id=identifier,
                    name=name,
                    kind="photo",
                    durations=(),
                    resolutions=_strings(raw.get("supported_image_sizes")),
                    aspect_ratios=_strings(raw.get("supported_aspect_ratios")),
                    supports_text="text" in inputs,
                    supports_references="image" in inputs
                    and raw.get("supported_image_references") is True,
                    max_image_references=raw.get("max_image_references"),
                    supported_parameters=_strings(raw.get("supported_parameters")),
                    price_rows=rows,
                    description=str(raw.get("description") or "")[:1200],
                )
        except (ValidationError, TypeError):
            continue
        if model.id not in seen:
            result.append(model)
            seen.add(model.id)
    if not result:
        raise UnavailableError("model_catalog_unavailable")
    return tuple(result)


def fetch_models(client: httpx.Client) -> tuple[VideoModel, ...]:
    try:
        response = client.get(f"{BASE_URL}/models")
        response.raise_for_status()
        payload: Any = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise UnavailableError("model_catalog_unavailable") from error
    return parse_models(payload)


@lru_cache(maxsize=2)
def _cached_models(period: int) -> tuple[VideoModel, ...]:
    # Ключ периода ограничивает срок снимка; при недоступности свежего каталога
    # публикация не получает молча устаревшие/придуманные ограничения.
    with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=False) as client:
        return fetch_models(client)


def routerai_models() -> tuple[VideoModel, ...]:
    return _cached_models(int(monotonic() // CACHE_SECONDS))
