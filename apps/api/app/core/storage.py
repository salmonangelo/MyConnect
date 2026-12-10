from pathlib import Path
from typing import Protocol

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class RecordingStorage(Protocol):
    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> str: ...
    def get_bytes(self, object_key: str) -> bytes: ...
    def backend_name(self) -> str: ...


class MinioRecordingStorage:
    def __init__(self) -> None:
        settings = get_settings()
        self.bucket = settings.S3_BUCKET_RECORDINGS
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=BotoConfig(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket)

    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        self.ensure_bucket()
        self.client.put_object(
            Bucket=self.bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        return object_key

    def get_bytes(self, object_key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return resp["Body"].read()

    def backend_name(self) -> str:
        return "minio"


class LocalFallbackStorage:
    def __init__(self, base_dir: str | None = None) -> None:
        settings = get_settings()
        self.base_path = Path(base_dir or settings.LOCAL_STORAGE_FALLBACK_DIR).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, object_key: str) -> Path:
        clean_key = object_key.lstrip("/").replace("..", "_")
        target = (self.base_path / clean_key).resolve()
        if not str(target).startswith(str(self.base_path)):
            raise ValueError("Invalid storage key")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def put_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        target = self._safe_path(object_key)
        target.write_bytes(data)
        return object_key

    def get_bytes(self, object_key: str) -> bytes:
        target = self._safe_path(object_key)
        return target.read_bytes()

    def backend_name(self) -> str:
        return "local"


def get_recording_storage() -> RecordingStorage:
    settings = get_settings()
    if settings.APP_ENV == "test":
        return LocalFallbackStorage()
    if not settings.S3_ENDPOINT_URL or not settings.S3_ACCESS_KEY or not settings.S3_SECRET_KEY:
        if settings.APP_ENV == "production":
            logger.warning("s3_unconfigured_recordings_not_persistent")
        return LocalFallbackStorage()
    try:
        storage = MinioRecordingStorage()
        storage.ensure_bucket()
        return storage
    except (BotoCoreError, ClientError, OSError) as exc:
        if settings.APP_ENV == "production":
            logger.warning("s3_unavailable_recordings_not_persistent", error=str(exc))
        else:
            logger.warning("minio_unavailable_using_local_fallback", error=str(exc))
        return LocalFallbackStorage()
