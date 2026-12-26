"""Publisher and read path for immutable map views."""

from __future__ import annotations

import hashlib
import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Callable
from uuid import uuid4

import pandas as pd
from google.api_core.exceptions import GoogleAPIError, NotFound
from google.auth.exceptions import GoogleAuthError
from google.cloud import storage

from config import (
    FIRE_COLUMNS,
    MAP_SNAPSHOT_BUCKET,
    MAP_SNAPSHOT_DIR,
    MAP_STORAGE_BUDGET_ENABLED,
)
from fire_data import DATA_AGE_SECONDS_ATTR, DATA_STALE_ATTR, fetch_fires
from incident_data import derive_incidents
from map_storage_budget import FirestoreMapStorageBudget
from published_fires import _atomic_write, _utc


MAP_DAYS = (1, 3, 5)
MAP_LAYERS = ("detections", "clusters")
GALICIA_WEATHER_MAX_BYTES = 256_000
MAP_MAX_BYTES = 8 * 1024 * 1024
MAP_PUBLICATION_INTERVAL_HOURS = 2
MAP_FRESH_FOR = timedelta(minutes=150)
MAP_USABLE_FOR = timedelta(hours=24)
PUBLICATION_ID_HEADER = "X-Publication-Id"
_VERSION_PATTERN = re.compile(r"[0-9a-f]{32}")


def _json(value) -> bytes:
    return json.dumps(value, allow_nan=False, separators=(",", ":")).encode("utf-8")


def _bounded_read(path: Path, max_bytes: int) -> bytes:
    with path.open("rb") as artifact:
        data = artifact.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("map artifact exceeds configured size limit")
    return data


def _artifact_name(layer: str, days: int) -> str:
    if layer not in MAP_LAYERS or days not in MAP_DAYS:
        raise ValueError("unsupported map view")
    return f"{layer}-{days}.json"


@dataclass(frozen=True)
class MapPublication:
    version: str
    published_at: datetime
    source_at: datetime
    age: timedelta
    checksums: dict[str, str]
    created: bool = False

    @property
    def headers(self) -> dict[str, str]:
        return {
            PUBLICATION_ID_HEADER: self.version,
            "X-Data-Stale": str(self.age >= MAP_FRESH_FOR).lower(),
            "X-Data-Age-Seconds": str(int(self.age.total_seconds())),
        }


class MapSnapshotStore:
    """Serve one serialized view per normal read and pin preload to its version."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self.pointer = self.directory / "latest-map"

    def _read(self, path: Path, max_bytes: int) -> bytes:
        return _bounded_read(path, max_bytes)

    @contextmanager
    def reserve_request_reads(self, amount: int):
        yield

    def _write(self, path: Path, content: bytes) -> None:
        _atomic_write(path, content)

    def read_galicia_weather(self, day: date) -> bytes:
        return self._read(self.directory / "galicia-weather" / f"{day.isoformat()}.geojson",
                          GALICIA_WEATHER_MAX_BYTES)

    def publish_galicia_weather(self, day: date, content: bytes) -> None:
        if len(content) > GALICIA_WEATHER_MAX_BYTES:
            raise ValueError("Galicia forecast exceeds the configured limit")
        self._write(self.directory / "galicia-weather" / f"{day.isoformat()}.geojson", content)

    def _pointer_generation(self) -> int | None:
        return None  # The local pilot has one writer.

    def _commit_pointer(self, version: str, generation: int | None) -> None:
        self._write(self.pointer, version.encode("ascii"))

    def _version_path(self, version: str) -> Path:
        if not _VERSION_PATTERN.fullmatch(version):
            raise ValueError("invalid publication version")
        return self.directory / version

    def read(self, *, now: datetime, version: str | None = None) -> MapPublication:
        return self._read_publication(now=now, version=version)

    def _read_publication(
        self, *, now: datetime, version: str | None = None, for_publish: bool = False,
    ) -> MapPublication:
        if version is None:
            version = self._read(self.pointer, 32).decode("ascii")
        directory = self._version_path(version)
        metadata = json.loads(self._read(directory / "manifest.json", 4096))
        published_at = _utc(datetime.fromisoformat(metadata["published_at"]))
        source_at = _utc(datetime.fromisoformat(metadata["source_at"]))
        age = _utc(now) - source_at
        if (
            metadata["version"] != version
            or source_at > published_at
            or (not for_publish and published_at > _utc(now))
            or age > MAP_USABLE_FOR
        ):
            raise ValueError("map publication has invalid or expired source data")
        return MapPublication(version, published_at, source_at, age, metadata["checksums"])

    def view(self, publication: MapPublication, layer: str, days: int) -> bytes:
        return self._read_artifact(publication, layer, days, MAP_MAX_BYTES)

    def _read_artifact(
        self, publication: MapPublication, layer: str, days: int, max_bytes: int,
    ) -> bytes:
        directory = self._version_path(publication.version)
        name = _artifact_name(layer, days)
        content = self._read(directory / name, max_bytes)
        if hashlib.sha256(content).hexdigest() != publication.checksums[name]:
            raise ValueError("map artifact checksum mismatch")
        return content

    def preload(
        self, publication: MapPublication, *, layer: str, days: int, paired: bool = False
    ) -> bytes:
        _artifact_name(layer, days)
        prefix = b'{"version":' + _json(publication.version) + b',"views":['
        chunks = [prefix]
        remaining = MAP_MAX_BYTES - len(prefix) - len(b"]}")
        for next_days in MAP_DAYS:
            for next_layer in MAP_LAYERS:
                if next_days == days and (paired or next_layer == layer):
                    continue
                entry = (b"," if len(chunks) > 1 else b"") + _json(
                    {"layer": next_layer, "days": next_days}
                )[:-1] + b',"data":'
                remaining -= len(entry) + len(b"}")
                if remaining <= 0:
                    raise ValueError("map preload exceeds configured size limit")
                data = self._read_artifact(publication, next_layer, next_days, remaining)
                chunks.extend((entry, data, b"}"))
                remaining -= len(data)
        return b"".join([*chunks, b"]}"])

    def publish(
        self, *, fetch: Callable[[int], pd.DataFrame], now: datetime
    ) -> MapPublication:
        """Run in one scheduled writer; readers may run concurrently."""
        now = _utc(now)
        generation = self._pointer_generation()
        try:
            current = self._read_publication(now=now, for_publish=True)
        except (FileNotFoundError, ValueError, TypeError, KeyError):
            current = None  # An unusable publication must not prevent recovery.
        slot_start = now.replace(
            hour=now.hour - now.hour % MAP_PUBLICATION_INTERVAL_HOURS,
            minute=0, second=0, microsecond=0,
        )
        if current and current.published_at >= slot_start:
            return current

        source_at = now
        artifacts = {}
        # Reserve space for the envelope around a preload response.
        remaining = MAP_MAX_BYTES - 1024
        for days in MAP_DAYS:
            frame = fetch(days)
            if bool(frame.attrs.get(DATA_STALE_ATTR, False)):
                raise ValueError("cannot publish stale source data")
            if not set(FIRE_COLUMNS).issubset(frame.columns):
                raise ValueError("source is missing public fire columns")
            capture_age = timedelta(seconds=int(frame.attrs.get(DATA_AGE_SECONDS_ATTR, 0)))
            source_at = min(source_at, now - capture_age)
            views = {
                "detections": frame[FIRE_COLUMNS].to_dict(orient="records"),
                "clusters": derive_incidents(frame, days).model_dump(mode="json"),
            }
            for layer, view in views.items():
                payload = _json(view)
                remaining -= len(payload)
                if remaining < 0:
                    raise ValueError("map publication exceeds configured size limit")
                artifacts[_artifact_name(layer, days)] = payload
        age = now - source_at
        if age > MAP_USABLE_FOR:
            raise ValueError("cannot publish expired source data")

        version = uuid4().hex
        directory = self._version_path(version)
        checksums = {}
        for name, content in artifacts.items():
            self._write(directory / name, content)
            checksums[name] = hashlib.sha256(content).hexdigest()
        self._write(
            directory / "manifest.json",
            _json({
                "version": version,
                "published_at": now.isoformat(),
                "source_at": source_at.isoformat(),
                "checksums": checksums,
            }),
        )
        self._commit_pointer(version, generation)
        return MapPublication(version, now, source_at, age, checksums, created=True)


class CloudMapSnapshotStore(MapSnapshotStore):
    """Store versions in a private bucket and compare-and-swap the live pointer."""

    def __init__(self, bucket: storage.Bucket, budget=None, *, writer: bool = False):
        super().__init__(Path("map-snapshots"))
        self.bucket = bucket
        self.budget = budget
        self.writer = writer
        self._request_reads_reserved = ContextVar(
            f"map_reads_reserved_{id(self)}", default=None
        )

    @contextmanager
    def reserve_request_reads(self, amount: int):
        if self.writer:
            raise OSError("publisher cannot use an API read reservation")
        self._reserve("read", amount=amount)
        token = self._request_reads_reserved.set(amount)
        try:
            yield
        finally:
            self._request_reads_reserved.reset(token)

    def _reserve(self, operation: str, *, amount: int = 1) -> None:
        if self.budget is None:
            raise OSError("map storage budget is not configured")
        self.budget.reserve(operation, writer=self.writer, amount=amount)

    def _blob(self, path: Path) -> storage.Blob:
        if path == self.pointer:
            name = "map-snapshots/latest-map"
        else:
            name = f"map-snapshots/versions/{path.parent.name}/{path.name}"
        return self.bucket.blob(name)

    def read_galicia_weather(self, day: date) -> bytes:
        # A separate allowance keeps the weather view from spending the map's reads.
        return self._read(self.directory / "galicia-weather" / f"{day.isoformat()}.geojson",
                          GALICIA_WEATHER_MAX_BYTES, operation="galicia-read")

    def _read(self, path: Path, max_bytes: int, *, operation: str = "read") -> bytes:
        try:
            # The range end is inclusive. Read one extra byte to detect overflow.
            reserved = self._request_reads_reserved.get()
            if self.writer or reserved is None:
                self._reserve(operation)
            elif reserved <= 0:
                raise OSError("map request exceeded its read reservation")
            else:
                self._request_reads_reserved.set(reserved - 1)
            content = self._blob(path).download_as_bytes(
                start=0, end=max_bytes, timeout=(3, 5), retry=None
            )
        except NotFound:
            raise FileNotFoundError("map object not found") from None
        except (GoogleAPIError, GoogleAuthError):
            raise OSError("map object unavailable") from None
        if len(content) > max_bytes:
            raise ValueError("map artifact exceeds configured size limit")
        return content

    def _upload(self, path: Path, content: bytes, generation: int) -> None:
        self._reserve("write")
        blob = self._blob(path)
        blob.cache_control = "private, no-store"
        blob.upload_from_string(
            content,
            content_type="text/plain" if path == self.pointer else "application/json",
            if_generation_match=generation,
            timeout=(3, 10),
            retry=None,
        )

    def _write(self, path: Path, content: bytes) -> None:
        self._upload(path, content, 0)

    def _pointer_generation(self) -> int:
        blob = self._blob(self.pointer)
        try:
            self._reserve("read")
            blob.reload(timeout=(3, 5), retry=None)
        except NotFound:
            return 0
        return int(blob.generation)

    def _commit_pointer(self, version: str, generation: int | None) -> None:
        assert generation is not None
        self._upload(self.pointer, version.encode("ascii"), generation)


@lru_cache(maxsize=4)
def get_map_store(directory: str, bucket: str, *, writer: bool = False) -> MapSnapshotStore:
    if bool(directory) == bool(bucket):
        raise ValueError("Configure exactly one of MAP_SNAPSHOT_DIR and MAP_SNAPSHOT_BUCKET")
    if bucket:
        if not MAP_STORAGE_BUDGET_ENABLED:
            raise OSError("map storage budget is not enabled")
        try:
            budget = FirestoreMapStorageBudget(bucket, enabled=True)
            return CloudMapSnapshotStore(
                storage.Client().bucket(bucket), budget=budget, writer=writer
            )
        except GoogleAuthError:
            raise OSError("map storage credentials unavailable") from None
    return MapSnapshotStore(directory)


def main() -> None:
    if not MAP_SNAPSHOT_DIR and not MAP_SNAPSHOT_BUCKET:
        raise SystemExit("Set MAP_SNAPSHOT_DIR or MAP_SNAPSHOT_BUCKET before publishing.")
    try:
        publication = get_map_store(
            MAP_SNAPSHOT_DIR, MAP_SNAPSHOT_BUCKET, writer=True
        ).publish(
            fetch=fetch_fires, now=datetime.now(timezone.utc)
        )
    except Exception as error:
        # Do not print acquisition or publication details, which may contain credentials.
        raise SystemExit(f"Map publication failed ({type(error).__name__}).") from None
    print(f"Map publication: {publication.version}", flush=True)
    if publication.created:
        print(json.dumps({
            "severity": "INFO",
            "event": "map.publication.created",
            "version": publication.version,
            "source_at": publication.source_at.isoformat(),
            "published_at": publication.published_at.isoformat(),
            "source_age_seconds": int(publication.age.total_seconds()),
        }), flush=True)


if __name__ == "__main__":
    main()
