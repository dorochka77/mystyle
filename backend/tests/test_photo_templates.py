"""Фото-шаблоны: контракт без длительности, ответ RouterAI /images, черновик Студии."""

import base64
import io
import json

import httpx
import pytest
from PIL import Image

from app.domain.catalog.contract import ContractError, compile_prompt
from app.domain.generation.execution import VideoRejectedError, VideoRequest
from app.domain.generation.photo import image_type
from app.infrastructure.generation.routerai import RouterAIProvider


def _jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 10, 10)).save(out, "JPEG")
    return out.getvalue()


def test_photo_contract_has_no_duration_and_needs_a_photo() -> None:
    c = compile_prompt(
        "Открытка, лицо {{photo1:Ваше фото}}", photo=True, max_photos=4, image_mode="references"
    )
    assert c.duration_s == 0
    assert "image 1" in c.prompt
    with pytest.raises(ContractError):
        compile_prompt("Открытка {{photo1}} {{duration:10}}", photo=True, image_mode="references")
    with pytest.raises(ContractError):
        compile_prompt("Открытка без фото", photo=True, image_mode="references")


def test_routerai_photo_goes_to_images_and_returns_bytes() -> None:
    seen: dict[str, object] = {}
    picture = _jpeg()

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "data": [{"b64_json": base64.b64encode(picture).decode()}],
                "usage": {"cost": 2.14},
            },
        )

    client = httpx.Client(
        base_url="https://routerai.test/api/v1", transport=httpx.MockTransport(handler)
    )
    provider = RouterAIProvider("k", client)
    req = VideoRequest(
        prompt="p",
        image_jpeg=None,
        duration_s=0,
        resolution="1K",
        model="stub/photo",
        kind="photo",
        images_jpeg=(picture,),
        image_mode="references",
    )
    job = provider.submit(req)
    assert seen["path"] == "/api/v1/images"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["model"] == "stub/photo"
    assert len(body["input_references"]) == 1
    assert job.status == "completed"
    assert job.cost_kopecks == 214
    assert provider.get(job.id).status == "completed"
    assert provider.download(job.id) == picture
    assert provider.get(job.id).status == "failed"  # картинка уже забрана


def test_routerai_photo_without_image_is_rejected() -> None:
    client = httpx.Client(
        base_url="https://routerai.test/api/v1",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"data": []})),
    )
    req = VideoRequest(
        prompt="p",
        image_jpeg=None,
        duration_s=0,
        resolution="1K",
        model="stub/photo",
        kind="photo",
        images_jpeg=(_jpeg(),),
        image_mode="references",
    )
    with pytest.raises(VideoRejectedError):
        RouterAIProvider("k", client).submit(req)


def test_image_type_detects_pictures_only() -> None:
    assert image_type(_jpeg()) == "image/jpeg"
    assert image_type(b"\x00\x00\x00\x18ftypmp42") is None
