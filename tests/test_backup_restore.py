import os
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.engine import make_url


POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="TEST_POSTGRES_URL is configured only in PostgreSQL integration CI",
)


def test_backup_and_restore_database_and_local_media(tmp_path):
    url = make_url(POSTGRES_URL)
    source_database = url.database
    target_database = f"findx_restore_{uuid.uuid4().hex[:12]}"
    probe_table = f"backup_probe_{uuid.uuid4().hex[:12]}"
    admin_args = {
        "host": url.host,
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password,
        "dbname": "postgres",
    }
    target_created = False

    with psycopg.connect(**admin_args, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_database)))
        target_created = True

    with psycopg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        dbname=source_database,
    ) as source:
        source.execute(
            sql.SQL("CREATE TABLE {} (id integer PRIMARY KEY, value text NOT NULL)").format(
                sql.Identifier(probe_table)
            )
        )
        source.execute(
            sql.SQL("INSERT INTO {} (id, value) VALUES (1, %s)").format(
                sql.Identifier(probe_table)
            ),
            ("must-survive-restore",),
        )

    backup_dir = tmp_path / "backups"
    source_root = tmp_path / "backup-source"
    restore_root = tmp_path / "restore-target"
    (source_root / "uploads").mkdir(parents=True)
    (source_root / "private-evidence").mkdir()
    restore_root.mkdir()
    (source_root / "uploads" / "listing-photo.jpg").write_bytes(b"public-photo-backup")
    (source_root / "private-evidence" / "claim-proof.pdf").write_bytes(b"private-evidence-backup")

    env = os.environ.copy()
    env.update({
        "POSTGRES_HOST": url.host or "localhost",
        "POSTGRES_PORT": str(url.port or 5432),
        "POSTGRES_USER": url.username or "findx",
        "POSTGRES_PASSWORD": url.password or "",
        "POSTGRES_DB": source_database or "",
        "BACKUP_DIR": str(backup_dir),
        "BACKUP_SOURCE_DIR": str(source_root),
        "BACKUP_S3_BUCKET": "",
        "OBJECT_STORAGE_BUCKET": "",
    })

    root = Path(__file__).resolve().parents[1]
    try:
        subprocess.run(
            [sys.executable, str(root / "scripts" / "backup.py")],
            env=env,
            check=True,
            timeout=120,
        )
        dumps = list(backup_dir.glob("findx-db-*.dump"))
        archives = list(backup_dir.glob("findx-media-*.tar.gz"))
        assert len(dumps) == 1
        assert len(archives) == 1

        restore_env = env.copy()
        restore_env.update({
            "POSTGRES_DB": target_database,
            "CONFIRM_RESTORE": "YES",
            "RESTORE_TARGET_DIR": str(restore_root),
        })
        subprocess.run(
            [
                sys.executable,
                str(root / "scripts" / "restore.py"),
                "--database-dump", str(dumps[0]),
                "--media-archive", str(archives[0]),
            ],
            env=restore_env,
            check=True,
            timeout=120,
        )

        with psycopg.connect(
            host=url.host,
            port=url.port or 5432,
            user=url.username,
            password=url.password,
            dbname=target_database,
        ) as restored:
            value = restored.execute(
                sql.SQL("SELECT value FROM {} WHERE id = 1").format(sql.Identifier(probe_table))
            ).fetchone()[0]
            assert value == "must-survive-restore"

        assert (restore_root / "uploads" / "listing-photo.jpg").read_bytes() == b"public-photo-backup"
        assert (restore_root / "private-evidence" / "claim-proof.pdf").read_bytes() == b"private-evidence-backup"
    finally:
        with psycopg.connect(**admin_args, autocommit=True) as admin:
            if target_created:
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                        sql.Identifier(target_database)
                    )
                )
        with psycopg.connect(
            host=url.host,
            port=url.port or 5432,
            user=url.username,
            password=url.password,
            dbname=source_database,
        ) as source:
            source.execute(
                sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(probe_table))
            )
