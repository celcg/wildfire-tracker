from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from google.cloud import firestore

from map_storage_budget import (
    API_READ_DAILY_LIMIT,
    CLASS_A_MONTHLY_LIMIT,
    GALICIA_READ_DAILY_LIMIT,
    PUBLISHER_READ_MONTHLY_LIMIT,
    FirestoreMapStorageBudget,
    MapStorageBudgetError,
)


class FakeSnapshot:
    def __init__(self, count):
        self.count = count

    def to_dict(self):
        return {"count": self.count}


class FirestoreBudgetTest(TestCase):
    def make_budget(self, count, *, writer=False, operation="read", enabled=True):
        ref = Mock()
        ref.get.return_value = FakeSnapshot(count)
        client = Mock()
        client.collection.return_value.document.return_value = ref
        transaction = Mock()
        client.transaction.return_value = transaction
        budget = FirestoreMapStorageBudget(
            "example-bucket",
            enabled=enabled,
            client=client,
            clock=lambda: datetime(2026, 11, 22, tzinfo=timezone.utc),
        )
        return budget, transaction, ref, client

    def test_reserves_atomically_and_uses_reader_daily_limit(self):
        budget, transaction, ref, client = self.make_budget(4)
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            budget.reserve("read")
        transaction.set.assert_called_once_with(ref, {
            "count": 5,
            "limit": API_READ_DAILY_LIMIT,
        })
        self.assertIn(
            "api-read-2026-11-22",
            client.collection.return_value.document.call_args.args[0],
        )

    def test_worst_case_amount_is_checked_and_charged_atomically(self):
        budget, transaction, _, _ = self.make_budget(API_READ_DAILY_LIMIT - 3)
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            budget.reserve("read", amount=3)
        transaction.set.assert_called_once()
        self.assertEqual(transaction.set.call_args.args[1]["count"], API_READ_DAILY_LIMIT)

        exhausted, tx, _, _ = self.make_budget(API_READ_DAILY_LIMIT - 2)
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            with self.assertRaises(MapStorageBudgetError):
                exhausted.reserve("read", amount=3)
        tx.set.assert_not_called()

    def test_writer_reads_use_separate_monthly_allowance(self):
        budget, transaction, ref, _ = self.make_budget(0, writer=True)
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            budget.reserve("read", writer=True)
        transaction.set.assert_called_once_with(ref, {
            "count": 1,
            "limit": PUBLISHER_READ_MONTHLY_LIMIT,
        })

    def test_galicia_reads_use_their_own_daily_allowance(self):
        # Together the readers stay within the agreed 1,000 reads per day.
        self.assertEqual((API_READ_DAILY_LIMIT, GALICIA_READ_DAILY_LIMIT), (800, 200))
        documents = {}

        def document(name):
            ref = Mock()
            ref.name = name
            ref.get.side_effect = lambda transaction: Mock(
                to_dict=lambda: documents.get(name)
            )
            return ref

        budget, transaction, _, client = self.make_budget(0)
        client.collection.return_value.document.side_effect = document
        transaction.set.side_effect = lambda ref, data: documents.update({ref.name: data})
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            budget.reserve("galicia-read", amount=GALICIA_READ_DAILY_LIMIT)
            with self.assertRaises(MapStorageBudgetError):
                budget.reserve("galicia-read")
            budget.reserve("read", amount=API_READ_DAILY_LIMIT)
            with self.assertRaises(MapStorageBudgetError):
                budget.reserve("read")
        self.assertEqual(
            {name.split("-", 1)[1]: data["count"] for name, data in documents.items()},
            {"galicia-read-2026-11-22": 200, "api-read-2026-11-22": 800},
        )

    def test_writes_use_shared_monthly_class_a_allowance(self):
        budget, transaction, ref, _ = self.make_budget(0, operation="write")
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            budget.reserve("write")
        transaction.set.assert_called_once_with(ref, {
            "count": 1,
            "limit": CLASS_A_MONTHLY_LIMIT,
        })

    def test_exhausted_or_disabled_budget_fails_closed_without_reservation(self):
        budget, transaction, _, _ = self.make_budget(API_READ_DAILY_LIMIT)
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            with self.assertRaises(MapStorageBudgetError):
                budget.reserve("read")
        transaction.set.assert_not_called()

        disabled, _, _, _ = self.make_budget(0, enabled=False)
        with self.assertRaises(MapStorageBudgetError):
            disabled.reserve("read")

    def test_firestore_error_fails_closed(self):
        budget, _, ref, _ = self.make_budget(0)
        ref.get.side_effect = RuntimeError("no network in tests")
        with patch.object(firestore, "transactional", side_effect=lambda fn: fn):
            with self.assertRaises(MapStorageBudgetError):
                budget.reserve("read")

    def test_transaction_retry_reloads_counter_before_reserving(self):
        budget, transaction, ref, _ = self.make_budget(0)
        ref.get.side_effect = [FakeSnapshot(0), FakeSnapshot(1)]

        def retry_once(callback):
            def consume(tx):
                callback(tx)
                callback(tx)
            return consume

        with patch.object(firestore, "transactional", side_effect=retry_once):
            budget.reserve("read")
        self.assertEqual(transaction.set.call_count, 2)
        self.assertEqual(transaction.set.call_args.args[1]["count"], 2)
