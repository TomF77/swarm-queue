import json
import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from random import Random
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from swarm_queue.firestore_learning import (
    DEMO_PROJECT,
    EMULATOR_HOST,
    EmulatorLearningBackend,
    digest,
)
from swarm_queue.learning import Candidate, Context, Outcome, recommend


@unittest.skipUnless(os.getenv("MYCELIUM_EMULATOR_TEST") == "1", "explicit emulator opt-in required")
class EmulatorTests(unittest.TestCase):
    def setUp(self):
        self.backend = EmulatorLearningBackend()
        self.addCleanup(self.backend._db.close)
        self.project = "test-" + uuid.uuid4().hex
        self.context = Context(self.project, "editorial", "check", "method", "1", "model")
        self.event = Outcome(
            self.context, "task", "attempt", "agent",
            datetime.now(timezone(timedelta(hours=2))), True, "reviewer", ("synthetic:record",),
        )

    def test_roundtrip_and_retry(self):
        self.assertTrue(self.backend.record(self.event, authorised_project=self.project))
        self.assertFalse(self.backend.record(self.event, authorised_project=self.project))
        self.assertEqual(self.backend.read(self.context, authorised_project=self.project), (self.event,))
        with self.assertRaisesRegex(ValueError, "conflicting attempt"):
            self.backend.record(replace(self.event, accepted=False), authorised_project=self.project)
        with self.assertRaises(PermissionError):
            self.backend.read(self.context, authorised_project="other")

    def test_concurrent_create_and_conflict(self):
        self.assertEqual(self.backend.read(self.context, authorised_project=self.project), ())
        payloads = (self.event, self.event, replace(self.event, accepted=False))
        start = Barrier(len(payloads), timeout=5)

        def record(event):
            start.wait()
            try:
                return self.backend.record(event, authorised_project=self.project), event
            except ValueError as conflict:
                if str(conflict) != "conflicting attempt":
                    raise
                return "conflict", event

        with ThreadPoolExecutor(max_workers=len(payloads)) as pool:
            results = list(pool.map(record, payloads))
        stored, = self.backend.read(self.context, authorised_project=self.project)
        self.assertEqual(sum(result is True for result, _ in results), 1)
        for result, event in results:
            if event != stored:
                self.assertEqual(result, "conflict")
            elif result is not True:
                self.assertIs(result, False)
        self.assertIs(self.backend.record(stored, authorised_project=self.project), False)

    def test_scope_isolation_and_client_rules(self):
        self.backend.record(self.event, authorised_project=self.project)
        foreign = replace(self.context, project="other-" + uuid.uuid4().hex)
        self.assertEqual(self.backend.read(foreign, authorised_project=foreign.project), ())
        with self.assertRaises(PermissionError):
            self.backend.record(self.event, authorised_project=foreign.project)
        with self.assertRaises(PermissionError):
            self.backend.read(self.context, authorised_project=foreign.project)

        base = f"http://{EMULATOR_HOST}/v1/projects/{DEMO_PROJECT}/databases/(default)/documents"
        collection = f"mycelium_demo_projects/{digest(self.project)}/outcomes"
        opener = build_opener(ProxyHandler({}))
        requests = (
            Request(f"{base}/{collection}/{digest(self.event.key)}"),
            Request(
                f"{base}/{collection}?documentId=client-test",
                data=b'{"fields":{"marker":{"stringValue":"synthetic"}}}',
                headers={"Content-Type": "application/json"},
                method="POST",
            ),
        )
        for request in requests:
            with self.subTest(method=request.get_method()):
                with self.assertRaises(HTTPError) as error:
                    opener.open(request, timeout=5)
                with error.exception as response:
                    self.assertEqual(response.code, 403)
                    self.assertEqual(json.load(response)["error"]["status"], "PERMISSION_DENIED")

    def test_failed_persistence_and_lost_acknowledgement(self):
        from google.api_core.exceptions import ServiceUnavailable
        from google.cloud.firestore_v1.document import DocumentReference

        with patch.object(DocumentReference, "create", side_effect=ServiceUnavailable("synthetic")):
            with self.assertRaises(ServiceUnavailable):
                self.backend.record(self.event, authorised_project=self.project)
        self.assertEqual(self.backend.read(self.context, authorised_project=self.project), ())

        create = DocumentReference.create

        def create_then_lose_ack(document, *args, **kwargs):
            create(document, *args, **kwargs)
            raise ServiceUnavailable("synthetic")

        with patch.object(DocumentReference, "create", create_then_lose_ack):
            with self.assertRaises(ServiceUnavailable):
                self.backend.record(self.event, authorised_project=self.project)
        self.assertFalse(self.backend.record(self.event, authorised_project=self.project))
        self.assertEqual(self.backend.read(self.context, authorised_project=self.project), (self.event,))

        candidate = Candidate(self.context, 1, 0, 0, True)
        with patch.object(self.backend, "read", side_effect=ServiceUnavailable("synthetic")):
            with self.assertRaises(ServiceUnavailable):
                recommend(
                    [candidate], self.backend,
                    authorised_project=self.project, now=self.event.at, rng=Random(1),
                )

    def test_explicit_transaction_abort_retries_are_bounded(self):
        from google.api_core.exceptions import Aborted
        from google.cloud.firestore_v1.document import DocumentReference

        with patch.object(DocumentReference, "create", side_effect=Aborted("synthetic")) as create:
            with self.assertRaises(Aborted):
                self.backend.record(self.event, authorised_project=self.project)
            self.assertEqual(create.call_count, 3)
        self.assertEqual(self.backend.read(self.context, authorised_project=self.project), ())
        self.assertTrue(self.backend.record(self.event, authorised_project=self.project))

    def test_adapter_rechecks_captured_sdk_endpoint(self):
        from google.cloud import firestore

        with patch.object(firestore, "Client", return_value=type("Stub", (), {"_emulator_host": "invalid"})()):
            with self.assertRaisesRegex(RuntimeError, "local emulator required"):
                EmulatorLearningBackend()

    def test_query_failure_does_not_return_partial_data(self):
        from google.api_core.exceptions import ServiceUnavailable
        from google.cloud.firestore_v1.query import Query

        def fail_after_partial_snapshot(*args, **kwargs):
            yield object()
            raise ServiceUnavailable("synthetic stream failure")

        with patch.object(Query, "stream", fail_after_partial_snapshot):
            with self.assertRaises(ServiceUnavailable):
                self.backend.read(self.context, authorised_project=self.project)

    def test_future_event_cannot_poison_a_context(self):
        future = replace(self.event, at=self.event.at + timedelta(days=1))
        with self.assertRaisesRegex(ValueError, "future event"):
            self.backend.record(future, authorised_project=self.project)
        self.assertEqual(self.backend.read(self.context, authorised_project=self.project), ())
        self.assertTrue(self.backend.record(self.event, authorised_project=self.project))

    def test_exact_scope_read_cap_fails_closed(self):
        collection = self.backend._collection(self.project)
        for start, stop in ((0, 500), (500, 1000)):
            batch = self.backend._db.batch()
            for index in range(start, stop):
                event = replace(self.event, attempt_id=str(index))
                data = asdict(event)
                data["context_hash"] = digest(data["context"])
                batch.create(collection.document(digest(event.key)), data)
            batch.commit(timeout=15)
        other_method = replace(self.context, method="other")
        foreign_event = replace(self.event, context=other_method, attempt_id="other-method")
        self.backend.record(foreign_event, authorised_project=self.project)
        self.assertEqual(len(self.backend.read(self.context, authorised_project=self.project)), 1000)
        self.backend.record(self.event, authorised_project=self.project)
        with self.assertRaisesRegex(RuntimeError, "no partial score"):
            self.backend.read(self.context, authorised_project=self.project)
