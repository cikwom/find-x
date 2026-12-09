#!/usr/bin/env python3
"""Create a database dump and local media archive; optionally copy to S3."""
import datetime as dt
import os
import pathlib
import subprocess
import tarfile
import tempfile

import boto3

stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
backup_dir = pathlib.Path(os.getenv("BACKUP_DIR", "/backups"))
backup_dir.mkdir(parents=True, exist_ok=True)
db_file = backup_dir / f"findx-db-{stamp}.dump"
media_file = backup_dir / f"findx-media-{stamp}.tar.gz"

env = os.environ.copy()
env["PGPASSWORD"] = env["POSTGRES_PASSWORD"]
subprocess.run([
    os.getenv("PG_DUMP_BIN", "pg_dump"), "--host", env.get("POSTGRES_HOST", "db"),
    "--port", env.get("POSTGRES_PORT", "5432"),
    "--username", env.get("POSTGRES_USER", "findx"),
    "--dbname", env.get("POSTGRES_DB", "findx"),
    "--format=custom", "--no-owner", "--file", str(db_file),
], env=env, check=True)

bucket = os.getenv("BACKUP_S3_BUCKET", "").strip()
source_bucket = os.getenv("OBJECT_STORAGE_BUCKET", "").strip()
with tempfile.TemporaryDirectory(prefix="findx-backup-") as temporary:
    object_root = pathlib.Path(temporary) / "object-storage"
    if source_bucket:
        args = {"region_name": os.getenv("OBJECT_STORAGE_REGION", "us-east-1")}
        endpoint = os.getenv("OBJECT_STORAGE_ENDPOINT_URL", "").strip()
        if endpoint:
            args["endpoint_url"] = endpoint
        client = boto3.client("s3", **args)
        backup_prefix = os.getenv("BACKUP_S3_PREFIX", "findx-backups").strip("/") + "/"
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=source_bucket):
            for item in page.get("Contents", []):
                key = item["Key"]
                if key.startswith("/") or ".." in pathlib.PurePosixPath(key).parts:
                    continue
                if key.startswith(backup_prefix):
                    continue
                destination = object_root / key
                destination.parent.mkdir(parents=True, exist_ok=True)
                client.download_file(source_bucket, key, str(destination))
    source_root = pathlib.Path(os.getenv("BACKUP_SOURCE_DIR", "/backup-source"))
    with tarfile.open(media_file, "w:gz") as archive:
        for name in ("uploads", "private-evidence"):
            source = source_root / name
            if source.exists():
                archive.add(source, arcname=name)
        if source_bucket and object_root.exists():
            archive.add(object_root, arcname="object-storage")
if bucket:
    client_args = {"region_name": os.getenv("OBJECT_STORAGE_REGION", "us-east-1")}
    endpoint = os.getenv("OBJECT_STORAGE_ENDPOINT_URL", "").strip()
    if endpoint:
        client_args["endpoint_url"] = endpoint
    backup_access_key = os.getenv("BACKUP_S3_ACCESS_KEY_ID", "").strip()
    backup_secret_key = os.getenv("BACKUP_S3_SECRET_ACCESS_KEY", "").strip()
    if backup_access_key:
        client_args["aws_access_key_id"] = backup_access_key
    if backup_secret_key:
        client_args["aws_secret_access_key"] = backup_secret_key
    client = boto3.client("s3", **client_args)
    prefix = os.getenv("BACKUP_S3_PREFIX", "findx-backups").strip("/")
    for path in (db_file, media_file):
        client.upload_file(
            str(path), bucket, f"{prefix}/{path.name}",
            ExtraArgs={"ServerSideEncryption": os.getenv("OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION", "AES256")},
        )

# Retain the most recent 14 local backup sets.
for path in sorted(backup_dir.glob("findx-*"), key=lambda item: item.stat().st_mtime, reverse=True)[28:]:
    path.unlink(missing_ok=True)
print(f"Backup completed: {db_file.name}, {media_file.name}")
