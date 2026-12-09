import os
import uuid

import boto3
import pytest
from botocore.exceptions import ClientError

from app import storage


S3_TEST_ENDPOINT = os.getenv("S3_TEST_ENDPOINT_URL")
pytestmark = pytest.mark.skipif(
    not S3_TEST_ENDPOINT,
    reason="S3_TEST_ENDPOINT_URL is configured only in S3 integration CI",
)


def test_s3_compatible_storage_round_trip_and_private_prefix(monkeypatch):
    bucket = f"findx-ci-{uuid.uuid4().hex[:16]}"
    monkeypatch.setenv("OBJECT_STORAGE_BUCKET", bucket)
    monkeypatch.setenv("OBJECT_STORAGE_REGION", "us-east-1")
    monkeypatch.setenv("OBJECT_STORAGE_ENDPOINT_URL", S3_TEST_ENDPOINT)
    monkeypatch.setenv("OBJECT_STORAGE_ACCESS_KEY_ID", os.getenv("S3_TEST_ACCESS_KEY", "test"))
    monkeypatch.setenv("OBJECT_STORAGE_SECRET_ACCESS_KEY", os.getenv("S3_TEST_SECRET_KEY", "test"))
    monkeypatch.setenv("OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION", "AES256")

    client = boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url=S3_TEST_ENDPOINT,
        aws_access_key_id=os.getenv("S3_TEST_ACCESS_KEY", "test"),
        aws_secret_access_key=os.getenv("S3_TEST_SECRET_KEY", "test"),
    )
    client.create_bucket(Bucket=bucket)

    public_name = f"public-{uuid.uuid4().hex}.jpg"
    private_name = f"evidence-{uuid.uuid4().hex}.pdf"
    public_data = b"findx-public-image-bytes"
    private_data = b"findx-private-evidence-bytes"

    try:
        storage.save_file(public_name, public_data, "image/jpeg", private=False)
        storage.save_file(private_name, private_data, "application/pdf", private=True)

        assert storage.read_file(public_name, private=False) == public_data
        assert storage.read_file(private_name, private=True) == private_data

        public_head = client.head_object(Bucket=bucket, Key=f"public/{public_name}")
        private_head = client.head_object(Bucket=bucket, Key=f"private/{private_name}")
        assert public_head["ServerSideEncryption"] == "AES256"
        assert private_head["ServerSideEncryption"] == "AES256"

        # Objects must not be made public through ACLs.
        assert client.get_bucket_acl(Bucket=bucket)["Grants"] == [
            {
                "Grantee": {
                    "Type": "CanonicalUser",
                    "ID": client.get_bucket_acl(Bucket=bucket)["Owner"]["ID"],
                },
                "Permission": "FULL_CONTROL",
            }
        ]

        storage.delete_file(public_name, private=False)
        storage.delete_file(private_name, private=True)
        for key in (f"public/{public_name}", f"private/{private_name}"):
            with pytest.raises(ClientError) as error:
                client.head_object(Bucket=bucket, Key=key)
            assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404
    finally:
        objects = client.list_objects_v2(Bucket=bucket).get("Contents", [])
        for item in objects:
            client.delete_object(Bucket=bucket, Key=item["Key"])
        client.delete_bucket(Bucket=bucket)
