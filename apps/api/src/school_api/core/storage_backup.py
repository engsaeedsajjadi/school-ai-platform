"""Copy the content bucket to a directory and back, for backups (docs/operations/BACKUP_RESTORE.md).

The database dump and this copy together are a full backup: rows name files only by their key.
Files land at ``<dir>/objects/<key>`` beside a ``manifest.json`` with each key's size, content
type and SHA-256, so a restore can refuse a copy that was changed or cut short. Keys come from
our own uploads (tenant/school/uuid), but a key that could leave the directory is refused on
both sides anyway, since a restore may be pointed at a copy from somewhere else.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from school_api.core.storage import CHUNK, ObjectStore, StorageUnavailableError

MANIFEST = "manifest.json"
FORMAT = 1


class BackupError(Exception):
    """The copy on disk is not usable; nothing more is written."""


@dataclass(frozen=True)
class Summary:
    objects: int
    bytes: int


def _safe_path(root: Path, key: str) -> Path:
    # Split by hand: PurePosixPath would fold "a//b" and "a/./b" into "a/b", and two keys
    # must never share one file.
    parts = key.split("/")
    if (
        not key
        or key.startswith("/")
        or "\\" in key
        or "\x00" in key
        or any(p in ("", ".", "..") for p in parts)
    ):
        raise BackupError(f"refusing object key {key!r}")
    path = root.joinpath(*parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise BackupError(f"refusing object key {key!r}")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def backup_bucket(store: ObjectStore, out: Path) -> Summary:
    """Write every object of the bucket under ``out``; ``out`` must be empty or missing."""
    if out.exists() and any(out.iterdir()):
        raise BackupError(f"{out} is not empty")
    objects_dir = out / "objects"
    objects_dir.mkdir(parents=True, exist_ok=True)
    client: Any = store.client
    entries: list[dict[str, Any]] = []
    total = 0
    try:
        pages = client.get_paginator("list_objects_v2").paginate(Bucket=store.bucket)
        for page in pages:
            for item in page.get("Contents", []):
                key = item["Key"]
                path = _safe_path(objects_dir, key)
                path.parent.mkdir(parents=True, exist_ok=True)
                obj = client.get_object(Bucket=store.bucket, Key=key)
                digest = hashlib.sha256()
                size = 0
                with path.open("wb") as fh:
                    for chunk in obj["Body"].iter_chunks(CHUNK):
                        fh.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
                entries.append(
                    {
                        "key": key,
                        "size": size,
                        "content_type": obj.get("ContentType", "application/octet-stream"),
                        "sha256": digest.hexdigest(),
                    }
                )
                total += size
    except (BotoCoreError, ClientError) as exc:
        raise StorageUnavailableError() from exc
    manifest = {"format": FORMAT, "bucket": store.bucket, "objects": entries}
    tmp = out / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, out / MANIFEST)
    return Summary(objects=len(entries), bytes=total)


def _read_manifest(src: Path) -> list[dict[str, Any]]:
    try:
        manifest = json.loads((src / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupError(f"no readable {MANIFEST} in {src}") from exc
    if manifest.get("format") != FORMAT or not isinstance(manifest.get("objects"), list):
        raise BackupError(f"{MANIFEST} has an unknown format")
    return list(manifest["objects"])


def verify_backup(src: Path) -> Summary:
    """Check every file against the manifest without touching the store."""
    entries = _read_manifest(src)
    objects_dir = src / "objects"
    total = 0
    for entry in entries:
        path = _safe_path(objects_dir, str(entry["key"]))
        if not path.is_file():
            raise BackupError(f"missing file for {entry['key']!r}")
        if path.stat().st_size != entry["size"] or _sha256(path) != entry["sha256"]:
            raise BackupError(f"file for {entry['key']!r} does not match the manifest")
        total += int(entry["size"])
    return Summary(objects=len(entries), bytes=total)


def restore_bucket(store: ObjectStore, src: Path) -> Summary:
    """Upload every file of a verified copy; an object with the same key is replaced."""
    summary = verify_backup(src)
    store.ensure_bucket()
    objects_dir = src / "objects"
    for entry in _read_manifest(src):
        path = _safe_path(objects_dir, str(entry["key"]))
        with path.open("rb") as fh:
            store.put(str(entry["key"]), fh, str(entry["content_type"]))
    return summary
