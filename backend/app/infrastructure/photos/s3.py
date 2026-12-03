"""Приватное объектное хранилище.

Байты клиенту API не отдаёт: после проверки владельца API отвечает редиректом
на короткоживущую подписанную ссылку, и браузер берёт файл прямо из S3.
"""

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.application.photos.storage import ObjectNotFoundError, ObjectStorage
from app.infrastructure.config import get_settings


class S3Storage:
    def __init__(
        self, client: Any, bucket: str, signer: Any = None, ttl_seconds: int = 600
    ) -> None:
        self._client = client
        # Подписывает ссылки для браузера; адрес в подписи должен быть тем, что видит браузер.
        self._signer = signer or client
        self._bucket = bucket
        self._ttl = ttl_seconds
        self._bucket_ready = False

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._bucket)
        self._bucket_ready = True

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._ensure_bucket()
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        try:
            obj = self._client.get_object(Bucket=self._bucket, Key=key)
        except ClientError as e:
            raise ObjectNotFoundError(key) from e
        body: bytes = obj["Body"].read()
        return body

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError:
            return False
        return True

    def url(
        self, key: str, download_as: str | None = None, *, ttl_seconds: int | None = None
    ) -> str:
        params: dict[str, str] = {
            "Bucket": self._bucket,
            "Key": key,
            "ResponseCacheControl": "private, no-store",
        }
        if download_as:
            params["ResponseContentDisposition"] = f'attachment; filename="{download_as}"'
        url: str = self._signer.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=min(self._ttl, ttl_seconds) if ttl_seconds is not None else self._ttl,
        )
        return url

    def upload_form(self, key: str, max_bytes: int) -> tuple[str, dict[str, str]]:
        """Подписанная форма: браузер кладёт файл прямо в бакет, размер ограничивает S3."""
        self._ensure_bucket()
        post = self._signer.generate_presigned_post(
            self._bucket,
            key,
            Conditions=[["content-length-range", 1, max_bytes]],
            ExpiresIn=self._ttl,
        )
        return post["url"], post["fields"]


class MemoryStorage:
    """Хранилище в памяти для тестов."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def get(self, key: str) -> bytes:
        if key not in self.objects:
            raise ObjectNotFoundError(key)
        return self.objects[key][0]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def url(
        self, key: str, download_as: str | None = None, *, ttl_seconds: int | None = None
    ) -> str:
        return f"https://s3.test/{key}" + (f"?download={download_as}" if download_as else "")

    def upload_form(self, key: str, max_bytes: int) -> tuple[str, dict[str, str]]:
        return "https://s3.test/bucket", {"key": key}


def _client(endpoint: str) -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key.get_secret_value(),
        aws_secret_access_key=s.s3_secret_key.get_secret_value(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 3},
        ),
    )


@lru_cache
def get_storage() -> ObjectStorage:
    s = get_settings()
    client = _client(s.s3_endpoint_url)
    public = s.s3_public_endpoint_url
    signer = _client(public) if public and public != s.s3_endpoint_url else client
    return S3Storage(client, s.s3_bucket, signer, s.s3_url_ttl_seconds)
