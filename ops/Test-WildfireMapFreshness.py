"""Read-only, operator-run freshness check for the private map snapshot."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone


DEFAULT_BUCKET = "wildfire-map-snapshots-us-440479996053"
VERSION = re.compile(r"[0-9a-f]{32}\Z")
BUCKET = re.compile(r"[a-z0-9][a-z0-9._-]{1,220}[a-z0-9]\Z")
FRESH_FOR = timedelta(minutes=150)
USABLE_FOR = timedelta(hours=24)


def parse_publication(pointer: bytes, manifest: bytes, now: datetime) -> tuple[str, timedelta]:
    version = pointer.decode("ascii")
    if not VERSION.fullmatch(version):
        raise ValueError("bad pointer: expected a 32-character lowercase hex version")
    try:
        data = json.loads(manifest)
        if not isinstance(data, dict) or data.get("version") != version:
            raise ValueError("version does not match pointer")
        source_at = datetime.fromisoformat(data["source_at"].replace("Z", "+00:00"))
        published_at = datetime.fromisoformat(data["published_at"].replace("Z", "+00:00"))
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError("bad manifest: missing or invalid fields") from exc
    if source_at.tzinfo is None or published_at.tzinfo is None:
        raise ValueError("bad manifest: timestamps must include a timezone")
    age = now.astimezone(timezone.utc) - source_at.astimezone(timezone.utc)
    if source_at > published_at or published_at > now:
        raise ValueError("bad manifest: timestamps are inconsistent or in the future")
    return version, age


def classify(age: timedelta) -> str:
    if age < timedelta(0):
        return "bad"
    if age < FRESH_FOR:
        return "fresh"
    if age <= USABLE_FOR:
        return "stale_usable"
    return "expired"


def read_object(uri: str) -> bytes:
    command = shutil.which("gcloud.cmd" if os.name == "nt" else "gcloud")
    if not command:
        raise RuntimeError("gcloud is unavailable")
    try:
        result = subprocess.run(
            [command, "storage", "cat", uri], capture_output=True, check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("gcloud read could not complete") from None
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip()
        if re.search(r"(not found|no urls matched|404|notfound)", message, re.I):
            raise FileNotFoundError(f"missing object: {uri}")
        raise RuntimeError("gcloud could not read the object with the active credentials")
    return result.stdout


def self_test() -> None:
    now = datetime(2026, 11, 28, tzinfo=timezone.utc)
    version = "a" * 32
    for minutes, expected in ((149, "fresh"), (150, "stale_usable"),
                              (1440, "stale_usable"), (1441, "expired")):
        source = now - timedelta(minutes=minutes)
        manifest = json.dumps({"version": version, "source_at": source.isoformat(),
                               "published_at": now.isoformat()}).encode()
        actual_version, age = parse_publication(version.encode(), manifest, now)
        assert actual_version == version and classify(age) == expected
    for pointer, manifest in ((b"oops", b"{}"),
                              (version.encode(), b"{}"),
                              (version.encode(), b"not json"),
                              (version.encode(), b"[]")):
        try:
            parse_publication(pointer, manifest, now)
        except (ValueError, KeyError, json.JSONDecodeError):
            pass
        else:
            raise AssertionError("invalid fixture unexpectedly passed")
    print("Freshness fixtures passed (149m, 150m, 24h, 24h+1m; malformed data).")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--self-test", action="store_true", help="run synthetic checks; no cloud access")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0

    if not BUCKET.fullmatch(args.bucket):
        parser.error("--bucket must be a Cloud Storage bucket name")
    base = f"gs://{args.bucket}/map-snapshots"
    try:
        # At most two object reads: the mutable pointer, then its immutable manifest.
        pointer = read_object(f"{base}/latest-map")
        version = pointer.decode("ascii")
        if not VERSION.fullmatch(version):
            raise ValueError("bad pointer: expected a 32-character lowercase hex version")
        manifest = read_object(f"{base}/versions/{version}/manifest.json")
        version, age = parse_publication(pointer, manifest, datetime.now(timezone.utc))
        status = classify(age)
        print(f"{status}: version={version} source_age_minutes={age.total_seconds() / 60:.1f}")
        return 0 if status == "fresh" else 1
    except FileNotFoundError as exc:
        print(f"missing: {exc}", file=sys.stderr)
    except (ValueError, KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"bad: {exc}", file=sys.stderr)
    except RuntimeError as exc:
        print(f"read_error: {exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
