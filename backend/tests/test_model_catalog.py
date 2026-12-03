"""Фиктивные данные проверяют контракт каталога, не характеристики реальных моделей."""

import httpx
import pytest

from app.application.generation.catalog import selected_model
from app.domain.errors import RejectedError, UnavailableError
from app.domain.generation.models import VideoModel
from app.infrastructure.generation.routerai_models import fetch_models, parse_models

MODEL = VideoModel(
    id="test/video",
    name="Example video model",
    durations=(5, 10),
    resolutions=("720p", "1080p"),
    aspect_ratios=("9:16",),
    frame_types=("first_frame",),
    supports_references=True,
    supports_text=True,
    max_image_references=5,
)


def payload() -> dict[str, object]:
    return {
        "data": [
            {
                "id": MODEL.id,
                "name": MODEL.name,
                "architecture": {
                    "output_modalities": ["video"],
                    "input_modalities": ["text", "image"],
                },
                "supported_durations": [-1, 5, 10],
                "supported_resolutions": list(MODEL.resolutions),
                "supported_aspect_ratios": list(MODEL.aspect_ratios),
                "supported_frame_images": list(MODEL.frame_types),
                "supports_reference_images": True,
                "max_image_references": 5,
            }
        ]
    }


def test_supported_frames_and_references() -> None:
    MODEL.check(duration_s=10, resolution="720p")
    MODEL.check(duration_s=5, resolution="1080p", image_mode="references", photo_count=5)
    MODEL.check(duration_s=5, resolution="720p", photo_count=0)
    assert selected_model(lambda: (MODEL,), MODEL.id) == MODEL


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"duration_s": 6}, "model_duration_invalid"),
        ({"resolution": "360p"}, "model_resolution_invalid"),
        ({"photo_count": -1}, "photo_count_invalid"),
        ({"photo_count": 2}, "model_photo_limit_exceeded"),
        ({"image_mode": "references", "photo_count": 6}, "model_photo_limit_exceeded"),
    ],
)
def test_rejects_unsupported_parameters(changes: dict[str, object], code: str) -> None:
    arguments = {"duration_s": 10, "resolution": "720p", **changes}
    with pytest.raises(RejectedError, match=code):
        MODEL.check(**arguments)


def test_unknown_reference_limit_is_not_unlimited() -> None:
    model = MODEL.model_copy(update={"max_image_references": None})
    model.check(duration_s=5, resolution="720p", image_mode="references", photo_count=1)
    with pytest.raises(RejectedError, match="model_photo_limit_unknown"):
        model.check(duration_s=5, resolution="720p", image_mode="references", photo_count=2)


@pytest.mark.parametrize(
    ("changes", "mode", "code"),
    [
        ({"frame_types": ()}, "first_frame", "model_first_frame_unsupported"),
        ({"supports_references": False}, "references", "model_references_unsupported"),
        ({"durations": ()}, "first_frame", "model_capabilities_unknown"),
    ],
)
def test_missing_capabilities_fail_closed(changes: dict[str, object], mode: str, code: str) -> None:
    model = MODEL.model_copy(update=changes)
    with pytest.raises(RejectedError, match=code):
        model.check(duration_s=5, resolution="720p", image_mode=mode)


def test_unknown_model_is_rejected() -> None:
    with pytest.raises(RejectedError, match="video_model_not_found"):
        selected_model(lambda: (MODEL,), "test/missing")


def test_only_video_models_and_no_duplicates() -> None:
    example = payload()
    row = example["data"][0]
    example["data"].extend(
        [row, {"id": "text/model", "architecture": {"output_modalities": ["text"]}}, None]
    )
    assert parse_models(example) == (MODEL,)


@pytest.mark.parametrize(
    "body", [None, {}, {"data": {}}, {"data": []}, {"data": [{"id": "broken"}]}]
)
def test_invalid_catalog_is_not_a_valid_empty_catalog(body: object) -> None:
    with pytest.raises(UnavailableError, match="model_catalog_unavailable"):
        parse_models(body)


def test_http_catalog_is_only_one_public_read() -> None:
    requests = []

    def transport(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload())

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        assert fetch_models(client) == (MODEL,)
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert str(requests[0].url) == "https://routerai.ru/api/v1/models"
    assert "Authorization" not in requests[0].headers


@pytest.mark.parametrize("status", [401, 429, 500, 503])
def test_catalog_error_does_not_attempt_generation_or_silent_fallback(status: int) -> None:
    requests = []

    def transport(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status, json={"error": "unavailable"})

    with (
        httpx.Client(transport=httpx.MockTransport(transport)) as client,
        pytest.raises(UnavailableError, match="model_catalog_unavailable"),
    ):
        fetch_models(client)
    assert len(requests) == 1
    assert requests[0].method == "GET"


def test_prices_per_second_by_resolution() -> None:
    raw = payload()
    item = raw["data"][0]  # type: ignore[index]
    item["video_pricing"] = [
        {"unit": "second", "variant": None, "resolution": None, "price": 2.5},
        {"unit": "second", "variant": "with_audio", "resolution": "1080p", "price": 5.5},
        {"unit": "second", "variant": "without_audio", "resolution": "1080p", "price": 4.0},
        {"unit": "image", "variant": "image_input", "resolution": None, "price": 1.0},
    ]
    (model,) = parse_models(raw)
    assert len(model.price_rows) == 4
    assert model.silenceable
    assert model.price_per_second("1080p") == 5.5
    assert model.price_per_second("1080p", audio=False) == 4.0
    assert model.price_per_second("480p") == 2.5
    assert MODEL.price_per_second("720p") is None


def test_reference_video_needs_video_input_and_references() -> None:
    with pytest.raises(RejectedError, match="model_video_unsupported"):
        MODEL.check(duration_s=5, resolution="720p", reference_video=True, photo_count=0)
    video = MODEL.model_copy(update={"supports_video_input": True})
    video.check(
        duration_s=5,
        resolution="720p",
        image_mode="references",
        photo_count=3,
        reference_video=True,
    )
    with pytest.raises(RejectedError, match="reference_video_needs_references"):
        video.check(duration_s=5, resolution="720p", photo_count=1, reference_video=True)


def test_catalog_keeps_every_capability_and_price_row() -> None:
    raw = payload()
    item = raw["data"][0]  # type: ignore[index]
    item["architecture"]["input_modalities"] = ["text", "image", "video", "audio"]
    item.update(
        {
            "generate_audio": True,
            "seed": False,
            "frames_exclusive_with_references": True,
            "video_input_billed": True,
            "supported_parameters": ["watermark"],
            "description": "Модель",
            "video_pricing": [
                {
                    "unit": "token",
                    "variant": "with_video_input",
                    "resolution": "1080p",
                    "price": 0.5,
                },
                {"unit": "second", "variant": None, "resolution": "720p", "price": 3.0},
            ],
        }
    )
    (model,) = parse_models(raw)
    assert model.supports_video_input
    assert model.supports_audio_input
    assert model.generates_audio is True
    assert model.supports_seed is False
    assert model.frames_exclusive_with_references
    assert model.video_input_billed
    assert model.supported_parameters == ("watermark",)
    assert [(r.unit, r.variant, r.resolution, r.price) for r in model.price_rows] == [
        ("token", "with_video_input", "1080p", 0.5),
        ("second", None, "720p", 3.0),
    ]
