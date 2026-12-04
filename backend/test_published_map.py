"""Published map payloads stay version-matched and never acquire data on reads."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import pandas as pd
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.api_core.exceptions import NotFound, PreconditionFailed, ServiceUnavailable

import main
from config import FIRE_COLUMNS
import published_map
from published_map import MAP_DAYS, CloudMapSnapshotStore, MapSnapshotStore, _atomic_write, _bounded_read
from rate_limit import rate_limiter


def empty_frame(_days):
    return pd.DataFrame(columns=FIRE_COLUMNS)


class PublishedMapTest(unittest.TestCase):
    def setUp(self):
        rate_limiter.reset()

    def test_snapshot_only_mode_limits_routes_and_fails_closed(self):
        with (
            patch.object(main, "MAP_SNAPSHOT_ONLY", True),
            patch.object(main, "MAP_SNAPSHOT_DIR", ""),
            patch.object(main, "MAP_SNAPSHOT_BUCKET", ""),
        ):
            app = main.create_app()
            routes = {route.path: route for route in app.routes}
            self.assertEqual(set(routes), {"/", "/fires", "/incidents", "/map-preload"})
            for path in ("/fires", "/incidents", "/map-preload"):
                self.assertIn(
                    main.enforce_rate_limit,
                    [dependency.call for dependency in routes[path].dependant.dependencies],
                )

            with patch("main.fetch_fires") as acquire:
                for call, args in (
                    (main.fires, {"days": 2}),
                    (main.incidents, {"days": 2}),
                ):
                    with self.assertRaises(HTTPException) as raised:
                        call(**args)
                    self.assertEqual(raised.exception.status_code, 422)
                for call, args in (
                    (main.fires, {"days": 1}),
                    (main.incidents, {"days": 3}),
                    (main.map_preload, {
                        "version": "a" * 32, "layer": "detections", "days": 1,
                    }),
                ):
                    with self.assertRaises(HTTPException) as raised:
                        call(**args)
                    self.assertEqual(raised.exception.status_code, 503)
                acquire.assert_not_called()

    def test_snapshot_only_unset_preserves_legacy_routes(self):
        with patch.object(main, "MAP_SNAPSHOT_ONLY", False):
            paths = {route.path for route in main.create_app().routes}
        self.assertIn("/stats", paths)
        self.assertIn("/internal/ingest", paths)

    def test_publish_is_idempotent_and_failed_pointer_preserves_previous_version(self):
        start = datetime(2026, 11, 21, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            store = MapSnapshotStore(directory)
            fetch = Mock(side_effect=empty_frame)
            first = store.publish(fetch=fetch, now=start)
            self.assertEqual([call.args[0] for call in fetch.call_args_list], list(MAP_DAYS))
            fetch.reset_mock()
            same_slot = store.publish(fetch=fetch, now=start + timedelta(hours=1, minutes=59))
            fetch.assert_not_called()
            self.assertEqual(first.version, same_slot.version)

            def fail_pointer(path, content):
                if path == store.pointer:
                    raise OSError("cannot replace pointer")
                return _atomic_write(path, content)

            later = start + timedelta(hours=2)
            with (
                patch("published_map._atomic_write", side_effect=fail_pointer),
                self.assertRaises(OSError),
            ):
                store.publish(fetch=fetch, now=later)
            self.assertEqual(store.read(now=later).version, first.version)
            self.assertEqual(
                store.read(now=start + timedelta(minutes=149)).headers["X-Data-Stale"], "false",
            )
            self.assertEqual(
                store.read(now=start + timedelta(minutes=150)).headers["X-Data-Stale"], "true",
            )
            with self.assertRaises(ValueError):
                store.read(now=start + timedelta(hours=25))

    def test_only_new_pointer_commit_reports_publication_event(self):
        start = datetime(2026, 11, 21, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            writer = MapSnapshotStore(directory)
            first = writer.publish(fetch=empty_frame, now=start)
            duplicate = writer.publish(fetch=empty_frame, now=start + timedelta(minutes=10))
            with (
                patch.object(published_map, "MAP_SNAPSHOT_DIR", directory),
                patch.object(published_map, "MAP_SNAPSHOT_BUCKET", ""),
                patch.object(published_map, "get_map_store") as get_store,
                patch("builtins.print") as output,
            ):
                get_store.return_value.publish.side_effect = [first, duplicate]
                published_map.main()
                published_map.main()
            records = [json.loads(call.args[0]) for call in output.call_args_list
                       if call.args[0].startswith("{")]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["event"], "map.publication.created")
            self.assertEqual(records[0]["version"], first.version)
            self.assertEqual(records[0]["source_age_seconds"], 0)

    def test_api_reads_only_selected_view_then_pins_preload_to_old_version(self):
        now = datetime.now(timezone.utc)
        previous_slot = now.replace(hour=now.hour - now.hour % 2, minute=0, second=0, microsecond=0) - timedelta(minutes=1)
        with tempfile.TemporaryDirectory() as directory:
            store = MapSnapshotStore(directory)
            older = store.publish(fetch=empty_frame, now=previous_slot)
            with (
                patch.object(main, "MAP_SNAPSHOT_DIR", directory),
                patch("main.fetch_fires") as acquire,
                patch("main.derive_incidents") as derive,
                TestClient(main.app) as client,
            ):
                with patch("published_map._bounded_read", wraps=_bounded_read) as reads:
                    response = client.get("/fires?days=1&refresh=true", headers={
                        "Origin": "http://localhost:5173",
                    })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), [])
                self.assertEqual(response.headers["X-Publication-Id"], older.version)
                self.assertEqual(response.headers["X-Data-Stale"], "false")
                self.assertIn("X-Publication-Id", response.headers["Access-Control-Expose-Headers"])
                self.assertEqual([call.args[0].name for call in reads.call_args_list], [
                    "latest-map", "manifest.json", "detections-1.json",
                ])

                newer = store.publish(fetch=empty_frame, now=now)
                self.assertNotEqual(newer.version, older.version)
                incident_response = client.get("/incidents?days=3")
                self.assertEqual(incident_response.headers["X-Publication-Id"], newer.version)
                self.assertEqual(incident_response.json()["days"], 3)

                preload = client.get("/map-preload", params={
                    "version": older.version, "layer": "detections", "days": 1,
                })
                self.assertEqual(preload.status_code, 200)
                self.assertEqual(preload.headers["X-Publication-Id"], older.version)
                body = preload.json()
                self.assertEqual(body["version"], older.version)
                self.assertEqual({(view["layer"], view["days"]) for view in body["views"]}, {
                    ("detections", 3), ("detections", 5),
                    ("clusters", 1), ("clusters", 3), ("clusters", 5),
                })
                for view in body["views"]:
                    if view["layer"] == "clusters":
                        self.assertEqual(view["data"]["days"], view["days"])
                    else:
                        self.assertEqual(view["data"], [])
                with patch("published_map._bounded_read", wraps=_bounded_read) as reads:
                    paired = client.get("/map-preload", params={
                        "version": older.version, "layer": "detections", "days": 1, "paired": True,
                    })
                self.assertEqual(paired.status_code, 200)
                self.assertEqual(paired.headers["X-Publication-Id"], older.version)
                self.assertEqual({(view["layer"], view["days"]) for view in paired.json()["views"]}, {
                    ("detections", 3), ("detections", 5), ("clusters", 3), ("clusters", 5),
                })
                self.assertEqual(len(reads.call_args_list), 5)
                acquire.assert_not_called()
                derive.assert_not_called()

    def test_unusable_publication_reports_retry_without_acquisition(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("main.fetch_fires") as acquire,
            TestClient(main.app) as client,
        ):
            with patch.object(main, "MAP_SNAPSHOT_DIR", directory):
                response = client.get("/incidents?days=1")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.headers["Retry-After"], "60")
            acquire.assert_not_called()

    def test_preload_uses_existing_app_check_and_rate_limit(self):
        with (
            patch("rate_limit.enforce_app_check", side_effect=HTTPException(403)) as attest,
            patch.object(rate_limiter.store, "consume") as consume,
            patch("main.get_map_store") as store,
            TestClient(main.app) as client,
        ):
            denied = client.get("/map-preload", params={
                "version": "a" * 32, "layer": "detections", "days": 1,
            })
            self.assertEqual(denied.status_code, 403)
            attest.assert_called_once()
            consume.assert_not_called()
            store.assert_not_called()
        with (
            patch.object(main, "MAP_SNAPSHOT_DIR", ""),
            patch.object(rate_limiter.store, "consume", wraps=rate_limiter.store.consume) as consume,
            TestClient(main.app) as client,
        ):
            client.get("/map-preload", params={
                "version": "a" * 32, "layer": "detections", "days": 1,
            })
            consume.assert_called_once()


class CloudPublishedMapTest(unittest.TestCase):
    def test_budget_is_reserved_before_cloud_storage_read(self):
        bucket = Mock()
        budget = Mock()
        budget.reserve.side_effect = OSError("budget unavailable")
        store = CloudMapSnapshotStore(bucket, budget=budget)

        with self.assertRaises(OSError):
            store._read(store.pointer, 32)

        budget.reserve.assert_called_once_with("read", writer=False, amount=1)
        bucket.blob.assert_not_called()

    def test_http_read_scope_reserves_worst_case_once(self):
        bucket = Mock()
        bucket.blob.return_value.download_as_bytes.return_value = b"{}"
        budget = Mock()
        store = CloudMapSnapshotStore(bucket, budget=budget)

        with store.reserve_request_reads(3):
            store._read(store.pointer, 32)
            store._read(store.pointer.parent / "manifest.json", 4096)

        budget.reserve.assert_called_once_with("read", writer=False, amount=3)
        self.assertEqual(bucket.blob.return_value.download_as_bytes.call_count, 2)

        budget.reset_mock()
        with store.reserve_request_reads(6):
            for index in range(5):
                store._read(store.pointer.parent / f"view-{index}.json", 4096)
        budget.reserve.assert_called_once_with("read", writer=False, amount=6)
        self.assertEqual(bucket.blob.return_value.download_as_bytes.call_count, 7)

    def test_active_scope_overflow_fails_without_a_second_reservation(self):
        bucket = Mock()
        bucket.blob.return_value.download_as_bytes.return_value = b"{}"
        budget = Mock()
        store = CloudMapSnapshotStore(bucket, budget=budget)

        with store.reserve_request_reads(1):
            store._read(store.pointer, 32)
            with self.assertRaisesRegex(OSError, "exceeded its read reservation"):
                store._read(store.pointer, 32)

        budget.reserve.assert_called_once_with("read", writer=False, amount=1)
        self.assertEqual(bucket.blob.return_value.download_as_bytes.call_count, 1)

    def test_reads_outside_request_scope_keep_per_rpc_reservations(self):
        bucket = Mock()
        bucket.blob.return_value.download_as_bytes.return_value = b"{}"
        budget = Mock()
        store = CloudMapSnapshotStore(bucket, budget=budget)

        store._read(store.pointer, 32)
        store._read(store.pointer, 32)

        self.assertEqual(budget.reserve.call_count, 2)
        budget.reserve.assert_called_with("read", writer=False, amount=1)

    def test_http_budget_failure_returns_503_before_any_bucket_rpc(self):
        bucket = Mock()
        budget = Mock()
        budget.reserve.side_effect = OSError("budget unavailable")
        store = CloudMapSnapshotStore(bucket, budget=budget)
        with (
            patch.object(main, "MAP_SNAPSHOT_BUCKET", "test-bucket"),
            patch("main.get_map_store", return_value=store),
            self.assertRaises(HTTPException) as raised,
        ):
            main._map_payload("detections", 1)
        self.assertEqual(raised.exception.status_code, 503)
        budget.reserve.assert_called_once_with("read", writer=False, amount=3)
        bucket.blob.assert_not_called()

    def test_preload_reserves_six_reads_before_any_bucket_rpc(self):
        bucket = Mock()
        budget = Mock()
        budget.reserve.side_effect = OSError("budget unavailable")
        store = CloudMapSnapshotStore(bucket, budget=budget)
        with (
            patch.object(main, "MAP_SNAPSHOT_BUCKET", "test-bucket"),
            patch("main.get_map_store", return_value=store),
            self.assertRaises(HTTPException) as raised,
        ):
            main._map_payload("detections", 1, version="a" * 32)
        self.assertEqual(raised.exception.status_code, 503)
        budget.reserve.assert_called_once_with("read", writer=False, amount=6)
        bucket.blob.assert_not_called()

    def test_competing_job_cannot_replace_pointer_and_api_can_read_pinned_version(self):
        objects = {}
        pointer = "map-snapshots/latest-map"
        bucket = Mock()
        store = CloudMapSnapshotStore(bucket, budget=Mock())
        now = datetime.now(timezone.utc)
        start = now.replace(hour=now.hour - now.hour % 2, minute=0, second=0, microsecond=0) - timedelta(hours=2)
        replace_pointer = False

        def blob(name):
            result = Mock()

            def reload(**_options):
                if name not in objects:
                    raise NotFound("absent")
                result.generation = objects[name][0]

            def download(*, start, end, **_options):
                if name not in objects:
                    raise NotFound("absent")
                return objects[name][1][start:end + 1]

            def upload(data, *, if_generation_match, **_options):
                current, original = objects.get(name, (0, None))
                if name == pointer and replace_pointer:
                    current += 1
                    objects[name] = (current, original)
                if if_generation_match != current:
                    raise PreconditionFailed("pointer changed")
                objects[name] = (current + 1, data)

            result.reload.side_effect = reload
            result.download_as_bytes.side_effect = download
            result.upload_from_string.side_effect = upload
            return result

        bucket.blob.side_effect = blob
        first = store.publish(fetch=empty_frame, now=start)
        self.assertEqual(objects[pointer][1], first.version.encode("ascii"))

        replace_pointer = True
        with self.assertRaises(PreconditionFailed):
            store.publish(fetch=empty_frame, now=start + timedelta(hours=2))
        self.assertEqual(store.read(now=start + timedelta(hours=2)).version, first.version)

        replace_pointer = False
        later = start + timedelta(hours=2)
        second = store.publish(fetch=empty_frame, now=later)
        self.assertNotEqual(second.version, first.version)
        self.assertEqual(store.read(now=later).version, second.version)
        earlier_reader = store.read(now=later, version=first.version)
        self.assertEqual(store.view(earlier_reader, "detections", 1), b"[]")

        with (
            patch.object(main, "MAP_SNAPSHOT_BUCKET", "test-private-bucket"),
            patch("main.get_map_store", return_value=store),
            patch("main.fetch_fires") as acquire,
            TestClient(main.app) as client,
        ):
            response = client.get("/fires?days=1")
            self.assertEqual(response.headers["X-Publication-Id"], second.version)
            self.assertEqual(response.json(), [])
            bucket.blob.side_effect = ServiceUnavailable("upstream error details")
            failed = client.get("/fires?days=1")
            self.assertEqual(failed.status_code, 503)
            self.assertNotIn("upstream error details", failed.text)
            acquire.assert_not_called()
