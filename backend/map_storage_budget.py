"""Shared Firestore guards for Cloud Storage map snapshot operations.

Every Cloud Storage RPC consumes one reservation before it is attempted. Failed
RPCs intentionally keep the reservation: this makes the limits conservative.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from threading import Lock

from google.cloud import firestore


CLASS_A_MONTHLY_LIMIT = 3_400
# The two daily reader limits add up to 1,000 Cloud Storage reads per UTC day.
API_READ_DAILY_LIMIT = 800
GALICIA_READ_DAILY_LIMIT = 200
PUBLISHER_READ_MONTHLY_LIMIT = 2_000
COLLECTION = "map_storage_budgets"


class MapStorageBudgetError(OSError):
    """A reservation could not safely be made, so the GCS call is blocked."""


class FirestoreMapStorageBudget:
    def __init__(self, bucket_name: str, *, enabled: bool, client=None, clock=None):
        self.bucket_hash = hashlib.sha256(bucket_name.encode("utf-8")).hexdigest()[:24]
        self.enabled = enabled
        self.client = client
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._client_lock = Lock()

    def reserve(self, operation: str, *, writer: bool = False, amount: int = 1) -> None:
        if not self.enabled:
            raise MapStorageBudgetError("map storage budget is not enabled")
        if operation == "write":
            limit = CLASS_A_MONTHLY_LIMIT
            period = self.clock().astimezone(timezone.utc).strftime("%Y-%m")
            kind = "class-a-write"
        elif operation in ("read", "galicia-read") and writer:
            limit = PUBLISHER_READ_MONTHLY_LIMIT
            period = self.clock().astimezone(timezone.utc).strftime("%Y-%m")
            kind = "publisher-read"
        elif operation == "read":
            limit = API_READ_DAILY_LIMIT
            period = self.clock().astimezone(timezone.utc).strftime("%Y-%m-%d")
            kind = "api-read"
        elif operation == "galicia-read":
            limit = GALICIA_READ_DAILY_LIMIT
            period = self.clock().astimezone(timezone.utc).strftime("%Y-%m-%d")
            kind = "galicia-read"
        else:
            raise ValueError("unsupported map storage operation")
        if type(amount) is not int or amount < 1:
            raise ValueError("reservation amount must be a positive integer")

        try:
            if self.client is None:
                with self._client_lock:
                    if self.client is None:
                        self.client = firestore.Client()
            client = self.client
            transaction = client.transaction()
            ref = client.collection(COLLECTION).document(
                f"{self.bucket_hash}-{kind}-{period}"
            )

            @firestore.transactional
            def consume(tx):
                snapshot = ref.get(transaction=tx)
                document = snapshot.to_dict()
                if document is not None and "count" not in document:
                    raise MapStorageBudgetError("map storage budget counter is invalid")
                raw_count = 0 if document is None else document["count"]
                if type(raw_count) is not int or raw_count < 0:
                    raise MapStorageBudgetError("map storage budget counter is invalid")
                count = raw_count
                if count + amount > limit:
                    raise MapStorageBudgetError("map storage budget exhausted")
                tx.set(ref, {"count": count + amount, "limit": limit})

            consume(transaction)
        except MapStorageBudgetError:
            raise
        except Exception:
            raise MapStorageBudgetError("map storage budget unavailable") from None
