"""Guarded restore utility. Use only against an isolated staging environment."""
import argparse
import os
import pathlib
import subprocess
import tarfile

import boto3

parser = argparse.ArgumentParser()
parser.add_argument("--database-dump", required=True)
parser.add_argument("--media-archive", required=True)
args = parser.parse_args()

if os.getenv("CONFIRM_RESTORE") != "YES":
    raise SystemExit("Refusing restore: set CONFIRM_RESTORE=YES after verifying this is a disposable/staging target.")

backup_dir = pathlib.Path(os.getenv("BACKUP_DIR", "/backups")).resolve()
dump = pathlib.Path(args.database_dump).resolve()
media = pathlib.Path(args.media_archive).resolve()
if backup_dir not in dump.parents or backup_dir not in media.parents or not dump.is_file() or not media.is_file():
    raise SystemExit("Restore inputs must be existing files inside the mounted backup directory.")

env = os.environ.copy()
env["PGPASSWORD"] = env["POSTGRES_PASSWORD"]
subprocess.run([
    os.getenv("PG_RESTORE_BIN", "pg_restore"), "--clean", "--if-exists", "--no-owner", "--exit-on-error",
    "--host", env.get("POSTGRES_HOST", "db"),
    "--port", env.get("POSTGRES_PORT", "5432"),
    "--username", env.get("POSTGRES_USER", "findx"),
    "--dbname", env.get("POSTGRES_DB", "findx"),
    str(dump),
], env=env, check=True)

target = pathlib.Path(os.getenv("RESTORE_TARGET_DIR", "/restore-target")).resolve()
target.mkdir(parents=True, exist_ok=True)
with tarfile.open(media, "r:gz") as archive:
    archive.extractall(path=target, filter="data")

object_root = target / "object-storage"
bucket = os.getenv("OBJECT_STORAGE_BUCKET", "").strip()
if object_root.exists():
    if not bucket:
        raise SystemExit("Archive contains S3 objects but OBJECT_STORAGE_BUCKET is not configured.")
    client_args = {"region_name": os.getenv("OBJECT_STORAGE_REGION", "us-east-1")}
    endpoint = os.getenv("OBJECT_STORAGE_ENDPOINT_URL", "").strip()
    if endpoint:
        client_args["endpoint_url"] = endpoint
    client = boto3.client("s3", **client_args)
    for path in object_root.rglob("*"):
        if path.is_file():
            key = path.relative_to(object_root).as_posix()
            client.upload_file(
                str(path), bucket, key,
                ExtraArgs={"ServerSideEncryption": os.getenv("OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION", "AES256")},
            )

print("Restore completed. Run migrations and application verification before exposing this environment.")
