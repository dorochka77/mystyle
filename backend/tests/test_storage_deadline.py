from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from app.api.photos.media import redirect_to
from app.domain.errors import NotFoundError
from app.infrastructure.photos.s3 import S3Storage


def test_presigned_url_cannot_outlive_video_deadline() -> None:
    signer = Mock()
    signer.generate_presigned_url.return_value = "https://s3.test/file"
    storage = S3Storage(signer, "private", ttl_seconds=600)
    response = redirect_to(
        storage, "video.mp4", expires_at=datetime.now(UTC) + timedelta(seconds=5)
    )
    assert response.status_code == 302
    assert 1 <= signer.generate_presigned_url.call_args.kwargs["ExpiresIn"] <= 5
    redirect_to(storage, "video.mp4", expires_at=datetime.now(UTC) + timedelta(days=1))
    assert signer.generate_presigned_url.call_args.kwargs["ExpiresIn"] == 600


def test_expired_video_never_gets_a_presigned_url() -> None:
    signer = Mock()
    storage = S3Storage(signer, "private")
    with pytest.raises(NotFoundError):
        redirect_to(storage, "video.mp4", expires_at=datetime.now(UTC) - timedelta(seconds=1))
    signer.generate_presigned_url.assert_not_called()
