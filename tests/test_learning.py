import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from random import Random
from swarm_queue.learning import *

NOW=datetime(2026,12,1,tzinfo=timezone.utc)
C=Context('alpha','editorial','check','method','1','model')
def event(i, accepted=True, context=C, at=NOW):
    return Outcome(context,'task',str(i),'agent',at,accepted,'reviewer',('synthetic:record',))

class Tests(unittest.TestCase):
    def setUp(self): self.b=MemoryLearningBackend(clock=lambda: NOW)
    def test_cold_start(self): self.assertEqual(estimate([],now=NOW).probability,.5)
    def test_repeated_success(self):
        self.assertAlmostEqual(estimate([event(1)],now=NOW).probability,2/3)
        self.assertAlmostEqual(estimate([event(i) for i in range(10)],now=NOW).probability,11/12)
    def test_negative_feedback(self):
        self.assertLess(estimate([event(1),event(2,False)],now=NOW).probability,2/3)
    def test_decay(self): self.assertAlmostEqual(estimate([event(1,at=NOW-timedelta(days=30))],now=NOW).probability,.6)
    def test_future(self):
        with self.assertRaises(ValueError): estimate([event(1,at=NOW+timedelta(seconds=1))],now=NOW)
    def test_idempotency_concurrent(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(lambda _:self.b.record(event(1),authorised_project='alpha'),range(50)))
        self.assertEqual(sum(result),1)
        self.assertEqual(len(self.b.read(C,authorised_project='alpha')),1)
    def test_conflicting_retry(self):
        self.b.record(event(1),authorised_project='alpha')
        with self.assertRaises(ValueError): self.b.record(event(1,False),authorised_project='alpha')
    def test_scope(self):
        self.b.record(event(1),authorised_project='alpha')
        foreign=replace(C,project='beta')
        self.assertEqual(self.b.read(foreign,authorised_project='beta'),())
        with self.assertRaises(PermissionError): self.b.read(C,authorised_project='beta')
        with self.assertRaises(PermissionError): self.b.record(event(1),authorised_project='beta')
    def test_model_version_isolation(self):
        self.b.record(event(1),authorised_project='alpha')
        self.assertEqual(self.b.read(replace(C,version='2'),authorised_project='alpha'),())
    def test_self_review_rejected(self):
        with self.assertRaises(ValueError): replace(event(1),reviewer='agent')
    def test_invalid_measurement(self):
        with self.assertRaises(ValueError): replace(event(1),cost=float('nan'))
    def test_gates(self):
        good=Candidate(C,1,0,0,True,True)
        bad=Candidate(replace(C,method='other'),100,0,0,False)
        optional=Candidate(replace(C,method='third'),100,0,0,True)
        self.assertEqual(recommend([bad,optional,good],self.b,authorised_project='alpha',now=NOW,rng=Random(1)),good)
        self.assertIsNone(recommend([bad],self.b,authorised_project='alpha',now=NOW,rng=Random(1)))
    def test_exploration(self):
        self.b.record(event(1),authorised_project='alpha')
        a=Candidate(C,1,0,0,True)
        b=Candidate(replace(C,method='new'),1,0,0,True)
        self.assertEqual(recommend([a,b],self.b,authorised_project='alpha',now=NOW,rng=Random(1),explore=1),b)
    def test_lesson_transfer_and_revocation(self):
        l=Lesson('L',1,'alpha',('beta',),'editorial','check exact source','synthetic:safe','curator',NOW+timedelta(days=1),True)
        self.b.put_curated_lesson(l)
        self.assertEqual(self.b.lessons(authorised_project='beta',workflow='editorial',now=NOW),(l,))
        self.assertEqual(self.b.lessons(authorised_project='gamma',workflow='editorial',now=NOW),())
        self.assertEqual(self.b.lessons(authorised_project='beta',workflow='media',now=NOW),())
        self.assertEqual(self.b.lessons(authorised_project='beta',workflow='editorial',now=l.expires_at),())
        self.b.put_curated_lesson(replace(l,version=2,revoked=True))
        self.assertEqual(self.b.lessons(authorised_project='beta',workflow='editorial',now=NOW),())
    def test_pending_lesson(self):
        self.b.put_curated_lesson(Lesson('L',1,'alpha',('beta',),'editorial','check','synthetic:safe','curator',NOW+timedelta(days=1)))
        self.assertEqual(self.b.lessons(authorised_project='beta',workflow='editorial',now=NOW),())

if __name__=='__main__': unittest.main()
