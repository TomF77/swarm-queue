"""Outcomes adapter for the local Firestore demo emulator."""

import json
import os
from dataclasses import asdict
from hashlib import sha256
from time import sleep

from .learning import Context, Outcome, _now_utc, _utc


EMULATOR_HOST = "127.0.0.1:8080"
DEMO_PROJECT = "demo-mycelium"
READ_CAP = 1000
RPC_TIMEOUT = 20
CREATE_TIMEOUT = 35
CREATE_ATTEMPTS = 3


def digest(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return sha256(payload).hexdigest()


class EmulatorLearningBackend:
    """An emulator-only server client. Trusted callers supply authorised scope."""

    def __init__(self, *, clock=_now_utc):
        if os.environ.get("FIRESTORE_EMULATOR_HOST") != EMULATOR_HOST:
            raise RuntimeError("local emulator required")
        from google.auth.credentials import AnonymousCredentials
        from google.cloud import firestore

        self._clock = clock
        client = firestore.Client(
            project=DEMO_PROJECT,
            credentials=AnonymousCredentials(),
            client_options={"api_endpoint": EMULATOR_HOST},
        )
        # The SDK captures the environment again at construction and opens its channel lazily.
        if client._emulator_host != EMULATOR_HOST:
            raise RuntimeError("local emulator required")
        self._db = client

    def _collection(self, project):
        return (
            self._db.collection("mycelium_demo_projects")
            .document(digest(project))
            .collection("outcomes")
        )

    def record(self, event, *, authorised_project):
        if event.context.project != authorised_project:
            raise PermissionError("scope mismatch")
        if event.at > _utc(self._clock()):
            raise ValueError("future event")
        from google.api_core.exceptions import Aborted, AlreadyExists

        doc = self._collection(authorised_project).document(digest(event.key))
        data = asdict(event)
        data["evidence_refs"] = list(event.evidence_refs)
        data["context_hash"] = digest(data["context"])
        for attempt in range(1, CREATE_ATTEMPTS + 1):
            try:
                doc.create(data, retry=None, timeout=CREATE_TIMEOUT)
            except Aborted:
                # The commit was explicitly aborted. An ambiguous transport failure
                # is propagated so the caller can replay the same immutable payload.
                if attempt == CREATE_ATTEMPTS:
                    raise
                sleep(0.05 * attempt)
            except AlreadyExists:
                previous = doc.get(retry=None, timeout=RPC_TIMEOUT).to_dict()
                if previous is None:
                    raise RuntimeError("existing attempt could not be read")
                if self._decode(previous) != event:
                    raise ValueError("conflicting attempt")
                return False
            else:
                return True

    @staticmethod
    def _decode(data):
        fields = dict(data)
        fields.pop("context_hash")
        fields["context"] = Context(**fields["context"])
        fields["evidence_refs"] = tuple(fields["evidence_refs"])
        return Outcome(**fields)

    def read(self, context, *, authorised_project):
        if context.project != authorised_project:
            raise PermissionError("scope mismatch")
        from google.api_core.retry import Retry
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self._collection(authorised_project).where(
            filter=FieldFilter("context_hash", "==", digest(asdict(context)))
        )
        no_retry = Retry(predicate=lambda error: False)
        docs = list(query.limit(READ_CAP + 1).stream(retry=no_retry, timeout=RPC_TIMEOUT))
        if len(docs) > READ_CAP:
            raise RuntimeError("proof read cap exceeded; no partial score")
        outcomes = tuple(self._decode(doc.to_dict()) for doc in docs)
        if any(outcome.context != context for outcome in outcomes):
            raise ValueError("stored outcome context mismatch")
        return outcomes
