"""Bucket backup and restore against the real S3 store the tests use (SeaweedFS)."""

import io
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from school_api import cli
from school_api.core.config import get_settings
from school_api.core.storage import ObjectStore, StorageUnavailableError, get_store
from school_api.core.storage_backup import (
    BackupError,
    _safe_path,
    backup_bucket,
    restore_bucket,
    verify_backup,
)


def _bucket(name: str) -> ObjectStore:
    base = get_store(get_settings())
    store = ObjectStore(base.client, name)
    store.ensure_bucket()
    return store


def _drop(store: ObjectStore) -> None:
    client = store.client
    keys = [o["Key"] for o in client.list_objects_v2(Bucket=store.bucket).get("Contents", [])]
    if keys:
        store.delete(keys)
    client.delete_bucket(Bucket=store.bucket)


@pytest.fixture
def buckets() -> Iterator[tuple[ObjectStore, ObjectStore]]:
    run = uuid.uuid4().hex[:10]
    source, target = _bucket(f"bk-src-{run}"), _bucket(f"bk-dst-{run}")
    yield source, target
    _drop(source)
    _drop(target)


def test_backup_then_restore_into_an_empty_bucket_gives_the_same_objects(
    tmp_path: Path, buckets: tuple[ObjectStore, ObjectStore]
) -> None:
    source, target = buckets
    big = bytes(range(256)) * 4000  # over one chunk
    files = {
        "t1/s1/a.pdf": (b"%PDF-1.7 a", "application/pdf"),
        "t1/s1/deep/b.bin": (big, "application/octet-stream"),
        "t2/s9/c.txt": ("سلام".encode(), "text/plain; charset=utf-8"),
    }
    for key, (data, ctype) in files.items():
        source.put(key, io.BytesIO(data), ctype)

    summary = backup_bucket(source, tmp_path / "copy")
    assert summary.objects == 3
    assert summary.bytes == sum(len(d) for d, _ in files.values())
    assert verify_backup(tmp_path / "copy") == summary

    assert restore_bucket(target, tmp_path / "copy") == summary
    for key, (data, ctype) in files.items():
        meta = target.head(key)
        assert meta is not None and meta.size == len(data) and meta.content_type == ctype
        assert b"".join(target.open(key).body) == data

    # A second restore over the same objects is harmless.
    assert restore_bucket(target, tmp_path / "copy") == summary


def test_restore_refuses_a_changed_or_incomplete_copy(
    tmp_path: Path, buckets: tuple[ObjectStore, ObjectStore]
) -> None:
    source, target = buckets
    source.put("t1/s1/a.txt", io.BytesIO(b"original"), "text/plain")
    source.put("t1/s1/b.txt", io.BytesIO(b"second"), "text/plain")
    copy = tmp_path / "copy"
    backup_bucket(source, copy)

    (copy / "objects" / "t1" / "s1" / "a.txt").write_bytes(b"tampered")
    with pytest.raises(BackupError, match="does not match"):
        restore_bucket(target, copy)
    (copy / "objects" / "t1" / "s1" / "a.txt").write_bytes(b"original")
    (copy / "objects" / "t1" / "s1" / "b.txt").unlink()
    with pytest.raises(BackupError, match="missing file"):
        restore_bucket(target, copy)
    # Nothing was uploaded by the refused restores.
    assert target.head("t1/s1/a.txt") is None


def test_backup_refuses_a_non_empty_directory(
    tmp_path: Path, buckets: tuple[ObjectStore, ObjectStore]
) -> None:
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "x").write_text("x")
    with pytest.raises(BackupError, match="not empty"):
        backup_bucket(buckets[0], tmp_path / "old")


@pytest.mark.parametrize(
    "key", ["../escape", "a/../../escape", "/abs", "a//b", "a/./b", "a\\b", "", "a\x00b"]
)
def test_keys_that_could_leave_the_directory_are_refused(tmp_path: Path, key: str) -> None:
    with pytest.raises(BackupError):
        _safe_path(tmp_path, key)


def test_a_manifest_naming_a_path_outside_the_copy_is_refused(
    tmp_path: Path, buckets: tuple[ObjectStore, ObjectStore]
) -> None:
    copy = tmp_path / "copy"
    (copy / "objects").mkdir(parents=True)
    (tmp_path / "secret").write_text("x")
    entry = {"key": "../secret", "size": 1, "content_type": "text/plain", "sha256": "0"}
    (copy / "manifest.json").write_text(json.dumps({"format": 1, "objects": [entry]}))
    with pytest.raises(BackupError, match="refusing"):
        restore_bucket(buckets[1], copy)


def test_cli_storage_backup_and_verify(
    tmp_path: Path, buckets: tuple[ObjectStore, ObjectStore], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, _ = buckets
    source.put("t1/s1/a.txt", io.BytesIO(b"hello"), "text/plain")
    monkeypatch.setenv("SCHOOL_STORAGE_BUCKET", source.bucket)
    get_settings.cache_clear()
    try:
        assert cli.main(["storage-backup", "--out", str(tmp_path / "c")]) == 0
        assert cli.main(["storage-backup", "--out", str(tmp_path / "c")]) == 1  # not empty
        assert cli.main(["storage-restore", "--from", str(tmp_path / "c"), "--verify-only"]) == 0
        (tmp_path / "c" / "objects" / "t1" / "s1" / "a.txt").write_bytes(b"HELLO")
        assert cli.main(["storage-restore", "--from", str(tmp_path / "c"), "--verify-only"]) == 1
    finally:
        get_settings.cache_clear()


def test_cli_storage_init_waits_for_a_store_that_is_still_starting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A store that answers before it can create buckets (SeaweedFS right after start)."""
    name = f"init-{uuid.uuid4().hex[:10]}"
    real_ensure = ObjectStore.ensure_bucket
    calls: list[int] = []

    def flaky(self: ObjectStore) -> None:
        calls.append(1)
        if len(calls) < 3:
            raise StorageUnavailableError()
        real_ensure(self)

    monkeypatch.setattr(ObjectStore, "ensure_bucket", flaky)
    monkeypatch.setattr("school_api.cli.time.sleep", lambda _s: None)
    monkeypatch.setenv("SCHOOL_STORAGE_BUCKET", name)
    get_settings.cache_clear()
    try:
        assert cli.main(["storage-init", "--wait", "30"]) == 0
        assert len(calls) == 3
        store = get_store(get_settings())
        store.client.head_bucket(Bucket=name)  # the bucket really exists
        _drop(store)
    finally:
        get_settings.cache_clear()


def test_cli_storage_init_gives_up_after_the_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(
        ObjectStore, "ensure_bucket", lambda self: (_ for _ in ()).throw(StorageUnavailableError())
    )
    monkeypatch.setattr("school_api.cli.time.sleep", slept.append)
    get_settings.cache_clear()
    try:
        assert cli.main(["storage-init", "--wait", "0"]) == 1
        assert slept == []
    finally:
        get_settings.cache_clear()


def test_cli_storage_init_names_the_kind_of_failure_but_not_the_endpoint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An endpoint nothing listens on (as a container reaching for its own localhost):
    the message says it could not connect, and leaks neither the address nor the key."""
    monkeypatch.setenv("SCHOOL_STORAGE_ENDPOINT_URL", "http://127.0.0.1:9")
    monkeypatch.setattr("school_api.cli.time.sleep", lambda _s: None)
    get_settings.cache_clear()
    try:
        assert cli.main(["storage-init", "--wait", "0"]) == 1
    finally:
        get_settings.cache_clear()
    err = capsys.readouterr().err
    assert "EndpointConnectionError" in err
    assert "127.0.0.1" not in err
    key = get_settings().storage_access_key
    assert key is None or key.get_secret_value() not in err


def test_cli_storage_init_fails_at_once_when_storage_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SCHOOL_STORAGE_ENDPOINT_URL", "")
    monkeypatch.setattr("school_api.cli.time.sleep", lambda _s: pytest.fail("must not wait"))
    get_settings.cache_clear()
    try:
        assert cli.main(["storage-init"]) == 1
    finally:
        get_settings.cache_clear()
