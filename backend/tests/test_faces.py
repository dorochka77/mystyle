"""Protect legacy paid crop geometry, not obsolete upload restrictions."""

import io
import uuid

import pytest
from PIL import Image

from app.application.photos.service import photo_face, ready_frame
from app.domain.photos.faces import Face
from app.infrastructure.persistence.models import Photo
from app.infrastructure.photos.s3 import MemoryStorage


def test_historical_paid_face_coordinates_are_preserved() -> None:
    photo = Photo(face_x=10, face_y=20, face_w=100, face_h=120)
    assert photo_face(photo) == Face(10, 20, 100, 120, 1.0)


@pytest.mark.parametrize(
    "coordinates", [{}, {"face_x": 10}, {"face_x": 10, "face_y": 20, "face_w": 0, "face_h": 40}]
)
def test_no_face_is_inferred_or_required(coordinates) -> None:
    assert photo_face(Photo(**coordinates)) is None


@pytest.mark.parametrize("legacy", [False, True])
def test_only_historical_face_bound_sources_use_the_old_frame(legacy: bool) -> None:
    output = io.BytesIO()
    Image.new("RGB", (800, 600), "red").save(output, "JPEG")
    storage = MemoryStorage()
    storage.put("original.jpg", output.getvalue(), "image/jpeg")
    photo = Photo(
        id=uuid.uuid4(),
        s3_key="original.jpg",
        width=800,
        height=600,
        **({"face_x": 300, "face_y": 100, "face_w": 200, "face_h": 250} if legacy else {}),
    )
    key = ready_frame(storage, photo)
    assert Image.open(io.BytesIO(storage.get(key))).size == ((720, 1280) if legacy else (800, 600))
    assert (key == photo.s3_key) is (not legacy)
