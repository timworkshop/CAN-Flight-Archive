#!/usr/bin/env python3
"""Incremental, compressed backup of CAN-Flight-Archive data to Cloudflare R2."""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import os
import pathlib
import shutil
import tempfile
from typing import Any

import boto3
import requests
from botocore.config import Config
from botocore.exceptions import ClientError

REPO = os.environ.get("GITHUB_REPOSITORY", "timworkshop/CAN-Flight-Archive")
ACCOUNT_ID = os.environ["R2_ACCOUNT_ID"]
ACCESS_KEY = os.environ["R2_ACCESS_KEY_ID"]
SECRET_KEY = os.environ["R2_SECRET_ACCESS_KEY"]
BUCKET = os.environ.get("R2_BUCKET", "personal-cloud-archive")
PREFIX = os.environ.get("R2_PREFIX", "05-project-backups/CAN-Flight-Archive").strip("/")
TOKEN = os.environ["GITHUB_TOKEN"]
RUN_ID = os.environ.get("GITHUB_RUN_ID", "manual")
SOURCE_COMMIT = os.environ.get("GITHUB_SHA", "unknown")
UTC_NOW = dt.datetime.now(dt.timezone.utc)
STAMP = UTC_NOW.strftime("%Y%m%dT%H%M%SZ")
API = "https://api.github.com"

s3 = boto3.client(
    "s3",
    endpoint_url=f"https://{ACCOUNT_ID}.r2.cloudflarestorage.com",
    region_name="auto",
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    config=Config(signature_version="s3v4", retries={"max_attempts": 5, "mode": "standard"}),
)
http = requests.Session()
http.headers.update({
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
})
uploaded: list[dict[str, Any]] = []
inventory: list[dict[str, Any]] = []
skipped = 0


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def head(key: str) -> dict[str, Any] | None:
    try:
        return s3.head_object(Bucket=BUCKET, Key=key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in ("404", "NoSuchKey", "NotFound") or status == 404:
            return None
        raise


def preserve_old_version(key: str, old: dict[str, Any]) -> None:
    old_sha = (old.get("Metadata") or {}).get("source-sha256")
    if not old_sha:
        old_sha = hashlib.sha256(f"{key}:{old.get('ETag','')}:{old.get('ContentLength',0)}".encode()).hexdigest()
    version_key = f"{PREFIX}/versions/{key}/{old_sha}"
    if head(version_key) is None:
        s3.copy_object(
            Bucket=BUCKET,
            Key=version_key,
            CopySource={"Bucket": BUCKET, "Key": key},
            MetadataDirective="COPY",
        )


def upload_file(path: pathlib.Path, key: str, source_path: str, source_commit: str,
                already_compressed: bool = False) -> None:
    global skipped
    digest = sha256_file(path)
    old = head(key)
    if old and (old.get("Metadata") or {}).get("source-sha256") == digest:
        skipped += 1
        inventory.append({
            "key": key,
            "source_path": source_path,
            "sha256": digest,
            "source_size": path.stat().st_size,
            "stored_size": old.get("ContentLength", 0),
        })
        return
    if old:
        preserve_old_version(key, old)

    temp_path = None
    try:
        if already_compressed:
            send_path = path
            content_type = "application/zip" if path.suffix.lower() == ".zip" else "application/gzip"
        else:
            fd, name = tempfile.mkstemp(prefix="can-r2-", suffix=".gz")
            os.close(fd)
            temp_path = pathlib.Path(name)
            with path.open("rb") as source, temp_path.open("wb") as raw_output:
                with gzip.GzipFile(filename="", mode="wb", fileobj=raw_output, mtime=0, compresslevel=6) as gz:
                    shutil.copyfileobj(source, gz, length=1024 * 1024)
            send_path = temp_path
            content_type = "application/gzip"

        s3.upload_file(
            str(send_path), BUCKET, key,
            ExtraArgs={
                "ContentType": content_type,
                "Metadata": {
                    "source-sha256": digest,
                    "source-path": source_path[:512],
                    "source-commit": source_commit[:64],
                    "source-size": str(path.stat().st_size),
                },
            },
        )
        item = {
            "key": key,
            "source_path": source_path,
            "sha256": digest,
            "source_size": path.stat().st_size,
            "stored_size": send_path.stat().st_size,
        }
        uploaded.append(item)
        inventory.append(item)
        print(f"UPLOADED {source_path} ({send_path.stat().st_size} bytes)", flush=True)
    finally:
        if temp_path:
            temp_path.unlink(missing_ok=True)


def upload_json(key: str, payload: bytes) -> None:
    digest = hashlib.sha256(payload).hexdigest()
    old = head(key)
    if old and (old.get("Metadata") or {}).get("source-sha256") == digest:
        return
    if old:
        preserve_old_version(key, old)
    s3.put_object(
        Bucket=BUCKET, Key=key, Body=payload, ContentType="application/json",
        Metadata={"source-sha256": digest},
    )


def api_json(url: str, params: dict[str, Any] | None = None):
    response = http.get(url, params=params, timeout=(20, 120))
    response.raise_for_status()
    return response.json()


def download(url: str, destination: pathlib.Path, accept: str = "application/octet-stream") -> None:
    with http.get(url, headers={"Accept": accept}, stream=True, timeout=(30, 300)) as response:
        response.raise_for_status()
        with destination.open("wb") as output:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    output.write(chunk)


def backup_release_assets(temp_root: pathlib.Path) -> int:
    count = 0
    page = 1
    while True:
        releases = api_json(f"{API}/repos/{REPO}/releases", {"per_page": 100, "page": page})
        if not releases:
            break
        for release in releases:
            tag = release.get("tag_name", "untagged")
            for asset in release.get("assets", []):
                name = asset["name"]
                key = f"{PREFIX}/historical-rollback/releases/{tag}/{name}"
                existing = head(key)
                if existing:
                    inventory.append({
                        "key": key,
                        "source_path": f"release:{tag}/{name}",
                        "sha256": (existing.get("Metadata") or {}).get("source-sha256", "unknown"),
                        "source_size": int((existing.get("Metadata") or {}).get("source-size", 0)),
                        "stored_size": existing.get("ContentLength", 0),
                    })
                    continue
                local = temp_root / f"{tag}--{name}"
                download(asset["url"], local)
                upload_file(local, key, f"release:{tag}/{name}", SOURCE_COMMIT, True)
                count += 1
        page += 1
    return count


def backup_fr24_artifacts(temp_root: pathlib.Path) -> int:
    count = 0
    page = 1
    while True:
        result = api_json(f"{API}/repos/{REPO}/actions/artifacts", {"per_page": 100, "page": page})
        artifacts = result.get("artifacts", [])
        if not artifacts:
            break
        for artifact in artifacts:
            name = artifact.get("name", "")
            if artifact.get("expired") or not name.lower().startswith("fr24-"):
                continue
            artifact_id = artifact["id"]
            safe_name = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
            filename = f"{artifact_id}-{safe_name}.zip"
            key = f"{PREFIX}/historical-rollback/actions-artifacts/{filename}"
            existing = head(key)
            if existing:
                inventory.append({
                    "key": key,
                    "source_path": f"actions-artifact:{artifact_id}/{name}",
                    "sha256": (existing.get("Metadata") or {}).get("source-sha256", "unknown"),
                    "source_size": int((existing.get("Metadata") or {}).get("source-size", 0)),
                    "stored_size": existing.get("ContentLength", 0),
                })
                continue
            local = temp_root / filename
            download(f"{API}/repos/{REPO}/actions/artifacts/{artifact_id}/zip", local, accept="application/vnd.github+json")
            upload_file(local, key, f"actions-artifact:{artifact_id}/{name}", SOURCE_COMMIT, True)
            count += 1
        if len(artifacts) < 100:
            break
        page += 1
    return count


def main() -> None:
    # Resolve the checkout root from this script location; GitHub reserves GITHUB_WORKSPACE and ignores overrides.
    root = pathlib.Path(__file__).resolve().parents[1]
    archive_root = pathlib.Path(os.environ.get("ARCHIVE_WORKSPACE", "archive-store")).resolve()
    if not (archive_root / "rolling-archive").is_dir():
        raise RuntimeError("Missing rolling-24h-arrival-archive branch checkout.")
    s3.head_bucket(Bucket=BUCKET)

    # Main repository data: full raw API responses, compact JSON, reports, and index.
    for folder_name in ("data", "web-data", "reports"):
        folder = root / folder_name
        if not folder.is_dir():
            raise RuntimeError(f"Required data directory is missing: {folder}")
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            compressed = path.suffix.lower() in (".gz", ".zip")
            key = f"{PREFIX}/main/{relative}" + ("" if compressed else ".gz")
            upload_file(path, key, relative, SOURCE_COMMIT, compressed)

    index = root / "index.html"
    if index.is_file():
        upload_file(index, f"{PREFIX}/main/index.html.gz", "index.html", SOURCE_COMMIT)

    # Separate durable historical rollback branch.
    archive_commit = os.environ.get("ARCHIVE_COMMIT", "unknown")
    archive_folder = archive_root / "rolling-archive"
    for path in sorted(archive_folder.rglob("*")):
        if path.is_file():
            relative = path.relative_to(archive_root).as_posix()
            compressed = path.suffix.lower() in (".gz", ".zip")
            key = f"{PREFIX}/historical-rollback/{relative}" + ("" if compressed else ".gz")
            upload_file(path, key, relative, archive_commit, compressed)

    with tempfile.TemporaryDirectory(prefix="can-flight-r2-") as temp:
        temp_root = pathlib.Path(temp)
        releases = backup_release_assets(temp_root)
        artifacts = backup_fr24_artifacts(temp_root)

    manifest = {
        "project": REPO,
        "bucket": BUCKET,
        "prefix": PREFIX,
        "backup_completed_at": UTC_NOW.isoformat(),
        "github_run_id": RUN_ID,
        "main_commit": SOURCE_COMMIT,
        "archive_branch": "rolling-24h-arrival-archive",
        "archive_commit": archive_commit,
        "uploaded_objects_this_run": len(uploaded),
        "skipped_unchanged_objects": skipped,
        "release_assets_uploaded_this_run": releases,
        "fr24_artifacts_uploaded_this_run": artifacts,
        "objects": inventory,
        "restore_notes": {
            "gzip": "Decompress objects ending in .gz to restore the original source files.",
            "release_assets": "Existing .json.gz release assets are stored without double compression.",
            "actions_artifacts": "FR24 GitHub Actions artifacts are retained as ZIP files.",
            "versions": "Previous content of replaced objects is retained under versions/.",
        },
    }
    payload = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    run_key = f"{PREFIX}/metadata/runs/{STAMP}-{RUN_ID}.json"
    upload_json(run_key, payload)
    upload_json(f"{PREFIX}/metadata/latest-manifest.json", payload)

    print(json.dumps({
        "status": "success",
        "bucket": BUCKET,
        "prefix": PREFIX,
        "uploaded": len(uploaded),
        "skipped_unchanged": skipped,
        "release_assets_uploaded": releases,
        "fr24_artifacts_uploaded": artifacts,
        "manifest": run_key,
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
