import os
import unittest
from dataclasses import replace
from datetime import timedelta, timezone, tzinfo
from random import Random
from unittest.mock import patch

from swarm_queue import PheromoneManager, SwarmAgent
from swarm_queue.agent import SwarmConfig
from swarm_queue.backends.memory import InMemoryBackend
from swarm_queue.firestore_learning import EmulatorLearningBackend
from swarm_queue.learning import Candidate, Lesson, MemoryLearningBackend, estimate, recommend

from test_learning import C, NOW, event


class ShadowRegressions(unittest.TestCase):
    def test_legacy_default_agent_and_imports(self):
        agent = SwarmAgent("worker")
        self.assertIsInstance(agent.backend, InMemoryBackend)
        self.assertEqual(agent.config, SwarmConfig())
        self.assertEqual(agent.get_pheromone_levels(["fresh"]), {"fresh": 0.0})
        self.assertIsNone(agent.select_task([]))
        task = {"id": 1, "task_type": "fresh"}
        self.assertIs(agent.select_task([task]), task)
        agent.deposit_pheromone(task, success=True)
        agent.deposit_pheromone(task, success=False)
        self.assertEqual(agent.get_pheromone_levels(["fresh"]), {"fresh": 1.0})
        self.assertTrue(callable(PheromoneManager))

    def test_adapter_rejects_missing_or_noncanonical_endpoint_before_import(self):
        for host in (None, "localhost:8080", "127.0.0.1:8787", "firestore.googleapis.com:443"):
            with self.subTest(host=host), patch.dict(os.environ):
                if host is None:
                    os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
                else:
                    os.environ["FIRESTORE_EMULATOR_HOST"] = host
                with self.assertRaisesRegex(RuntimeError, "local emulator required"):
                    EmulatorLearningBackend()

    def test_superseded_knowledge_does_not_resurface(self):
        backend = MemoryLearningBackend()
        lesson = Lesson(
            "L", 1, "alpha", ("beta",), "editorial", "check source", "synthetic:source",
            "curator", NOW + timedelta(days=2), True,
        )
        backend.put_curated_lesson(lesson)
        pending = replace(lesson, version=2, approved=False)
        self.assertTrue(backend.put_curated_lesson(pending))
        self.assertFalse(backend.put_curated_lesson(pending))
        with self.assertRaisesRegex(ValueError, "version"):
            backend.put_curated_lesson(lesson)
        with self.assertRaisesRegex(ValueError, "origin"):
            backend.put_curated_lesson(replace(lesson, version=3, origin="other"))
        approved = replace(lesson, version=3, targets=("gamma",))
        backend.put_curated_lesson(approved)
        for target, expected in (("beta", ()), ("gamma", (approved,))):
            self.assertEqual(backend.lessons(authorised_project=target, workflow="editorial", now=NOW), expected)
        self.assertEqual(
            backend.lessons(authorised_project="gamma", workflow="editorial", now=approved.expires_at), (),
        )

    def test_outcome_timestamps_use_elapsed_time_and_canonical_retry(self):
        class AmbiguousLocalTime(tzinfo):
            def utcoffset(self, value):
                return timedelta(hours=0 if value.fold else 1)

        local = AmbiguousLocalTime()
        first = NOW.replace(year=2026, month=10, day=25, hour=1, minute=30, tzinfo=local, fold=0)
        second = first.replace(fold=1)
        backend = MemoryLearningBackend(clock=lambda: NOW)
        original = event(1, at=first)
        self.assertTrue(backend.record(original, authorised_project="alpha"))
        alternate_offset = replace(original, at=first.astimezone(timezone.utc))
        self.assertFalse(backend.record(alternate_offset, authorised_project="alpha"))
        with self.assertRaisesRegex(ValueError, "conflicting attempt"):
            backend.record(replace(original, at=second), authorised_project="alpha")
        self.assertAlmostEqual(estimate([original], now=second, half_life_days=1/24).probability, 0.6)

    def test_foreign_and_ineligible_candidates_never_read_and_duplicate_context_reads_once(self):
        backend = MemoryLearningBackend()
        candidate = Candidate(C, 1, 0, 0, True)
        high = replace(candidate, value=2)
        foreign = replace(high, context=replace(C, project="beta"), value=100, mandatory=True)
        ineligible = replace(high, context=replace(C, method="ineligible"), eligible=False)
        with patch.object(backend, "read", wraps=backend.read) as read:
            picked = recommend(
                [candidate, high, foreign, ineligible],
                backend, authorised_project="alpha", now=NOW, rng=Random(1), explore=0,
            )
        self.assertEqual(picked, high)
        read.assert_called_once_with(C, authorised_project="alpha")

    def test_future_event_cannot_poison_a_context(self):
        backend = MemoryLearningBackend(clock=lambda: NOW)
        with self.assertRaisesRegex(ValueError, "future event"):
            backend.record(event(1, at=NOW + timedelta(seconds=1)), authorised_project="alpha")
        self.assertEqual(backend.read(C, authorised_project="alpha"), ())
        backend.record(event(1), authorised_project="alpha")
        candidate = Candidate(C, 1, 0, 0, True)
        self.assertEqual(
            recommend([candidate], backend, authorised_project="alpha", now=NOW, rng=Random(1)),
            candidate,
        )

    def test_unrepresentable_wire_fields_rejected(self):
        for fields in ({"schema_version": True}, {"tokens": 2**63}, {"context": "alpha"},
                       {"reviewer": " agent "}, {"evidence_refs": (" ",)}, {"task_id": " \n"},
                       {"cost": 10**400}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(event(1), **fields)
