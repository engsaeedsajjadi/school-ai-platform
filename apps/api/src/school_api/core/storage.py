"""S3-compatible object storage for uploaded files (ADR-0015).

Any S3 API works (SeaweedFS in the Compose stack, Ceph RGW, Garage, a cloud bucket). Keys are
always prefixed with the tenant and school id, so a key can only be built from a row that
row-level security already let the caller read. Buckets stay private: browsers never talk to
the store directly; they fetch files through the API with a short-lived signed URL.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import IO, TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from school_api.core.config import Settings
from school_api.core.errors import AppError

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client

CHUNK = 256 * 1024


class StorageUnavailableError(AppError):
    def __init__(self) -> None:
        super().__init__(
            503, "storage_unavailable", "File storage is not configured or not reachable"
        )


@dataclass(frozen=True)
class StoredObject:
    size: int
    content_type: str
    etag: str


@dataclass
class ObjectStream:
    status: int  # 200, or 206 for a range
    size: int  # bytes in this answer
    total: int  # bytes in the whole object
    content_range: str | None
    body: Iterator[bytes]


class ObjectStore:
    def __init__(self, client: "S3Client", bucket: str) -> None:
        self._client = client
        self.bucket = bucket

    @property
    def client(self) -> "S3Client":
        """The raw S3 client, for whole-bucket work such as backups."""
        return self._client

    def ensure_bucket(self) -> None:
        try:
            try:
                self._client.head_bucket(Bucket=self.bucket)
            except ClientError:
                self._client.create_bucket(Bucket=self.bucket)
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailableError() from exc

    def put(self, key: str, data: IO[bytes], content_type: str) -> None:
        try:
            self._client.upload_fileobj(
                data, self.bucket, key, ExtraArgs={"ContentType": content_type}
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageUnavailableError() from exc

    def head(self, key: str) -> StoredObject | None:
        try:
            meta = self._client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise StorageUnavailableError() from exc
        except BotoCoreError as exc:
            raise StorageUnavailableError() from exc
        return StoredObject(
            size=meta["ContentLength"],
            content_type=meta.get("ContentType", "application/octet-stream"),
            etag=meta.get("ETag", "").strip('"'),
        )

    def open(self, key: str, byte_range: tuple[int, int | None] | None = None) -> ObjectStream:
        """Stream an object, or the inclusive byte range (start, end) of it."""
        args: dict[str, str] = {"Bucket": self.bucket, "Key": key}
        if byte_range is not None:
            start, end = byte_range
            args["Range"] = f"bytes={start}-{'' if end is None else end}"
        try:
            obj = self._client.get_object(**args)  # type: ignore[arg-type]
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code == "InvalidRange":
                raise AppError(
                    416, "range_not_satisfiable", "Requested range is not valid"
                ) from exc
            if code in ("404", "NoSuchKey", "NotFound"):
                raise AppError(404, "not_found", "file not found") from exc
            raise StorageUnavailableError() from exc
        except BotoCoreError as exc:
            raise StorageUnavailableError() from exc
        content_range = obj.get("ContentRange")
        size = obj["ContentLength"]
        total = int(content_range.rsplit("/", 1)[1]) if content_range else size
        body = obj["Body"]
        return ObjectStream(
            status=206 if content_range else 200,
            size=size,
            total=total,
            content_range=content_range,
            body=body.iter_chunks(CHUNK),
        )

    def delete(self, keys: list[str]) -> None:
        for start in range(0, len(keys), 1000):
            batch = keys[start : start + 1000]
            try:
                self._client.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True},
                )
            except (BotoCoreError, ClientError) as exc:
                raise StorageUnavailableError() from exc


def storage_configured(settings: Settings) -> bool:
    return bool(settings.storage_endpoint_url and settings.storage_bucket)


@lru_cache(maxsize=4)
def _client(
    endpoint: str, region: str, access_key: str | None, secret_key: str | None
) -> "S3Client":
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            s3={"addressing_style": "path"},
            retries={"max_attempts": 3, "mode": "standard"},
            connect_timeout=5,
            read_timeout=60,
            # Only send checksums the store asked for: several S3-compatible stores reject
            # the newer default CRC trailers.
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def get_store(settings: Settings) -> ObjectStore:
    endpoint, bucket = settings.storage_endpoint_url, settings.storage_bucket
    if not endpoint or not bucket:
        raise StorageUnavailableError()
    client = _client(
        endpoint,
        settings.storage_region,
        settings.storage_access_key.get_secret_value() if settings.storage_access_key else None,
        settings.storage_secret_key.get_secret_value() if settings.storage_secret_key else None,
    )
    return ObjectStore(client, bucket)
