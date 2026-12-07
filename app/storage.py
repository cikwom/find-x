"""Private-by-default object storage with a local filesystem development backend.

S3-compatible storage is selected when OBJECT_STORAGE_BUCKET is configured.
Objects are never made public by ACL; public listing media is served through
an application route, while private evidence is only served after authorization.
"""
import os
from pathlib import Path

from fastapi import HTTPException

LOCAL_PUBLIC_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
LOCAL_PRIVATE_DIR = Path(os.getenv("PRIVATE_EVIDENCE_DIR", "private_evidence"))


def _s3_client():
    import boto3
    from botocore.config import Config

    kwargs = {
        "region_name": os.getenv("OBJECT_STORAGE_REGION", "us-east-1"),
        "config": Config(s3={"addressing_style": "path"}),
    }
    endpoint = os.getenv("OBJECT_STORAGE_ENDPOINT_URL", "").strip()
    access_key = os.getenv("OBJECT_STORAGE_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("OBJECT_STORAGE_SECRET_ACCESS_KEY", "").strip()
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    if access_key:
        kwargs["aws_access_key_id"] = access_key
    if secret_key:
        kwargs["aws_secret_access_key"] = secret_key
    return boto3.client("s3", **kwargs)


def object_storage_enabled() -> bool:
    return bool(os.getenv("OBJECT_STORAGE_BUCKET", "").strip())


def _object_key(storage_name: str, private: bool) -> str:
    if not storage_name or "/" in storage_name or "\\" in storage_name or ".." in storage_name:
        raise ValueError("Invalid storage object name.")
    return f"{'private' if private else 'public'}/{storage_name}"


def save_file(storage_name: str, data: bytes, content_type: str, *, private: bool) -> None:
    key = _object_key(storage_name, private)
    bucket = os.getenv("OBJECT_STORAGE_BUCKET", "").strip()
    if bucket:
        try:
            _s3_client().put_object(
                Bucket=bucket, Key=key, Body=data, ContentType=content_type,
                ServerSideEncryption=os.getenv("OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION", "AES256"),
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="File storage is temporarily unavailable.") from exc
        return
    directory = LOCAL_PRIVATE_DIR if private else LOCAL_PUBLIC_DIR
    directory.mkdir(parents=True, exist_ok=True)
    (directory / storage_name).write_bytes(data)


def read_file(storage_name: str, *, private: bool) -> bytes:
    key = _object_key(storage_name, private)
    bucket = os.getenv("OBJECT_STORAGE_BUCKET", "").strip()
    if bucket:
        try:
            response = _s3_client().get_object(Bucket=bucket, Key=key)
            return response["Body"].read()
        except Exception as exc:
            # Do not leak provider errors or bucket/key details to clients.
            from botocore.exceptions import ClientError
            if isinstance(exc, ClientError) and exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                raise HTTPException(status_code=404, detail="File not found.") from exc
            raise HTTPException(status_code=503, detail="File storage is temporarily unavailable.") from exc
    directory = LOCAL_PRIVATE_DIR if private else LOCAL_PUBLIC_DIR
    path = directory / storage_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    return path.read_bytes()


def local_file_path(storage_name: str, *, private: bool) -> Path | None:
    if object_storage_enabled():
        return None
    _object_key(storage_name, private)
    directory = LOCAL_PRIVATE_DIR if private else LOCAL_PUBLIC_DIR
    return directory / storage_name


def storage_backend() -> str:
    return "s3" if object_storage_enabled() else "local"


def delete_file(storage_name: str, *, private: bool) -> None:
    key = _object_key(storage_name, private)
    bucket = os.getenv("OBJECT_STORAGE_BUCKET", "").strip()
    if bucket:
        try:
            _s3_client().delete_object(Bucket=bucket, Key=key)
        except Exception:
            # The orphan sweeper/retention policy can remove a failed cleanup later.
            pass
        return
    directory = LOCAL_PRIVATE_DIR if private else LOCAL_PUBLIC_DIR
    (directory / storage_name).unlink(missing_ok=True)
