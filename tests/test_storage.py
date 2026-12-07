from io import BytesIO

from app import storage


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.put_calls = []

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs["Body"]

    def get_object(self, **kwargs):
        return {"Body": BytesIO(self.objects[(kwargs["Bucket"], kwargs["Key"])])}


def test_local_storage_keeps_public_and_private_files_separate(tmp_path, monkeypatch):
    monkeypatch.delenv("OBJECT_STORAGE_BUCKET", raising=False)
    monkeypatch.setattr(storage, "LOCAL_PUBLIC_DIR", tmp_path / "public")
    monkeypatch.setattr(storage, "LOCAL_PRIVATE_DIR", tmp_path / "private")

    storage.save_file("a.jpg", b"public", "image/jpeg", private=False)
    storage.save_file("b.pdf", b"secret", "application/pdf", private=True)

    assert storage.read_file("a.jpg", private=False) == b"public"
    assert storage.read_file("b.pdf", private=True) == b"secret"
    assert not (tmp_path / "public" / "b.pdf").exists()
    assert not (tmp_path / "private" / "a.jpg").exists()


def test_s3_storage_uses_separate_private_and_public_prefixes(monkeypatch):
    monkeypatch.setenv("OBJECT_STORAGE_BUCKET", "findx-private-bucket")
    fake = FakeS3()
    monkeypatch.setattr(storage, "_s3_client", lambda: fake)

    storage.save_file("public.jpg", b"public-bytes", "image/jpeg", private=False)
    storage.save_file("evidence.pdf", b"private-bytes", "application/pdf", private=True)

    assert ("findx-private-bucket", "public/public.jpg") in fake.objects
    assert ("findx-private-bucket", "private/evidence.pdf") in fake.objects
    assert storage.read_file("public.jpg", private=False) == b"public-bytes"
    assert storage.read_file("evidence.pdf", private=True) == b"private-bytes"
    assert all(call["ServerSideEncryption"] == "AES256" for call in fake.put_calls)
    assert all("ACL" not in call for call in fake.put_calls)


def test_storage_rejects_path_traversal():
    import pytest
    with pytest.raises(ValueError):
        storage.save_file("../secrets.pdf", b"secret", "application/pdf", private=True)
