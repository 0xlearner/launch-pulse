"""Object storage with one key layout for both backends: a local directory or Cloudflare R2 (S3 API)."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from launch_pulse.settings import Settings


class Storage(Protocol):
    backend: str

    def write_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str: ...

    def read_bytes(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def uri(self, key: str) -> str:
        """Location of `key` as DuckDB reads it (a filesystem path or r2://bucket/key)."""
        ...


class LocalStorage:
    backend = "local"

    def __init__(self, root: Path):
        self.root = root

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError(f"key escapes storage root: {key!r}")
        return path

    def write_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)  # atomic on POSIX: readers never see half-written files
        return str(path)

    def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def uri(self, key: str) -> str:
        return str(self.root.resolve() / key)


class R2Storage:
    backend = "r2"

    def __init__(self, account_id: str, access_key_id: str, secret_access_key: str, bucket: str):
        import boto3  # imported lazily: local-only users never need credentials
        from botocore.config import Config

        self.bucket = bucket
        self._s3 = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            # R2 returns transient 503s now and then: retry with backoff rather than fail a paid run
            config=Config(retries={"max_attempts": 10, "mode": "adaptive"}),
        )

    def write_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        self._s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return self.uri(key)

    def read_bytes(self, key: str) -> bytes:
        return self._s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self._s3.delete_object(Bucket=self.bucket, Key=key)

    def uri(self, key: str) -> str:
        return f"r2://{self.bucket}/{key}"


def from_settings(s: Settings) -> Storage:
    if s.storage_backend == "local":
        return LocalStorage(s.local_data_dir)
    missing = [
        n
        for n, v in {
            "R2_ACCOUNT_ID": s.r2_account_id,
            "R2_ACCESS_KEY_ID": s.r2_access_key_id,
            "R2_SECRET_ACCESS_KEY": s.r2_secret_access_key,
            "R2_BUCKET": s.r2_bucket,
        }.items()
        if not v
    ]
    if missing:
        raise ValueError(f"STORAGE_BACKEND=r2 but these are unset: {', '.join(missing)}")
    return R2Storage(s.r2_account_id, s.r2_access_key_id, s.r2_secret_access_key, s.r2_bucket)  # type: ignore[arg-type]
