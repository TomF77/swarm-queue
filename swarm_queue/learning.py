"""Opt-in, shadow-only learning contract. Existing SwarmAgent is unchanged.
Trusted server callers only: authentication and eligibility are upstream.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from math import sqrt
from random import Random
from re import fullmatch
from sys import float_info
from threading import RLock
from typing import Protocol


def _utc(t: datetime) -> datetime:
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError('timezone-aware timestamp required')
    return t.astimezone(timezone.utc)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _valid_nonnegative_number(value) -> bool:
    return type(value) in (int, float) and 0 <= value <= float_info.max


def _canonical_text(value, limit):
    return (
        isinstance(value, str) and 0 < len(value) <= limit
        and fullmatch(r"\S(?:[^\r\n]*\S)?", value) is not None
    )


@dataclass(frozen=True)
class Context:
    project: str
    workflow: str
    task_type: str
    method: str
    version: str
    model: str

    def __post_init__(self):
        if not all(_canonical_text(v, 128) for v in vars(self).values()):
            raise ValueError('invalid context')


@dataclass(frozen=True)
class Outcome:
    context: Context
    task_id: str
    attempt_id: str
    agent: str
    at: datetime
    accepted: bool
    reviewer: str
    evidence_refs: tuple[str, ...]
    cost: float | None = None
    tokens: int | None = None
    seconds: float | None = None
    schema_version: int = 1

    def __post_init__(self):
        object.__setattr__(self, 'at', _utc(self.at))
        if not isinstance(self.context, Context):
            raise ValueError('context required')
        if type(self.schema_version) is not int or self.schema_version != 1 or type(self.accepted) is not bool:
            raise ValueError('invalid schema or outcome')
        if not all(_canonical_text(x, 128) for x in (self.task_id, self.attempt_id, self.agent, self.reviewer)):
            raise ValueError('IDs and reviewer required')
        if self.agent == self.reviewer:
            raise ValueError('self review not accepted')
        if not isinstance(self.evidence_refs, tuple) or not 1 <= len(self.evidence_refs) <= 10 or not all(_canonical_text(x, 512) for x in self.evidence_refs):
            raise ValueError('bounded evidence refs required')
        for field in ("cost", "seconds"):
            value = getattr(self, field)
            if value is not None:
                if not _valid_nonnegative_number(value):
                    raise ValueError("invalid measurement")
                object.__setattr__(self, field, float(value))
        if self.tokens is not None and (type(self.tokens) is not int or not 0 <= self.tokens <= 2**63 - 1):
            raise ValueError('invalid tokens')

    @property
    def key(self):
        return self.context.project, self.task_id, self.attempt_id


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    version: int
    origin: str
    targets: tuple[str, ...]
    workflow: str
    instruction: str
    evidence_ref: str
    reviewer: str
    expires_at: datetime
    approved: bool = False
    revoked: bool = False

    def __post_init__(self):
        object.__setattr__(self, 'expires_at', _utc(self.expires_at))
        if (
            type(self.version) is not int or self.version < 1
            or not isinstance(self.targets, tuple) or not self.targets
            or not all(_canonical_text(t, 128) and t != '*' for t in self.targets)
            or len(set(self.targets)) != len(self.targets)
        ):
            raise ValueError('explicit target projects required')
        metadata = (
            (self.lesson_id, 128), (self.origin, 128), (self.workflow, 128),
            (self.evidence_ref, 512), (self.reviewer, 128),
        )
        if type(self.approved) is not bool or type(self.revoked) is not bool:
            raise ValueError('lesson states must be boolean')
        if (
            not all(_canonical_text(value, limit) for value, limit in metadata)
            or not isinstance(self.instruction, str)
            or not self.instruction.strip()
            or len(self.instruction) > 4000
        ):
            raise ValueError('lesson metadata required')


class LearningBackend(Protocol):
    def record(self, event: Outcome, *, authorised_project: str) -> bool: ...
    def read(self, context: Context, *, authorised_project: str) -> tuple[Outcome, ...]: ...


class MemoryLearningBackend:
    """A reference ledger, not a production authorisation service or job queue."""
    def __init__(self, *, clock=_now_utc):
        self._clock = clock
        self._events = {}
        self._lessons = {}
        self._lock = RLock()

    def record(self, event, *, authorised_project):
        if event.context.project != authorised_project:
            raise PermissionError('scope mismatch')
        if event.at > _utc(self._clock()):
            raise ValueError("future event")
        with self._lock:
            old = self._events.get(event.key)
            if old is not None:
                if old != event:
                    raise ValueError('conflicting attempt')
                return False
            self._events[event.key] = event
            return True

    def read(self, context, *, authorised_project):
        if context.project != authorised_project:
            raise PermissionError('scope mismatch')
        with self._lock:
            return tuple(e for e in self._events.values() if e.context == context)

    def put_curated_lesson(self, lesson: Lesson):
        """Trusted curator only; instruction and reference must be sanitised upstream."""
        with self._lock:
            old = self._lessons.get(lesson.lesson_id)
            if old is not None:
                if old == lesson:
                    return False
                if lesson.origin != old.origin:
                    raise ValueError('lesson origin must remain stable')
                if lesson.version <= old.version:
                    raise ValueError('lesson version must increase')
            self._lessons[lesson.lesson_id] = lesson
            return True

    def lessons(self, *, authorised_project, workflow, now):
        now = _utc(now)
        with self._lock:
            return tuple(l for l in self._lessons.values() if l.approved and not l.revoked and now < l.expires_at and authorised_project in l.targets and l.workflow == workflow)


@dataclass(frozen=True)
class Estimate:
    probability: float
    posterior_sd: float
    effective_n: float
    observations: int


def estimate(events, *, now, half_life_days=30.0):
    now = _utc(now)
    if not _valid_nonnegative_number(half_life_days) or half_life_days == 0:
        raise ValueError('invalid half life')
    s = f = 0.0
    n = 0
    for e in events:
        age = (now - e.at).total_seconds() / 86400
        if age < 0:
            raise ValueError('future event')
        w = 2 ** (-age / half_life_days)
        if e.accepted:
            s += w
        else:
            f += w
        n += 1
    a,b = 1+s,1+f
    return Estimate(a/(a+b), sqrt(a*b/((a+b)**2*(a+b+1))), s+f, n)


@dataclass(frozen=True)
class Candidate:
    context: Context
    value: float
    cost: float
    failure_cost: float
    eligible: bool
    mandatory: bool = False

    def __post_init__(self):
        if not isinstance(self.context, Context):
            raise ValueError("context required")
        if not all(
            _valid_nonnegative_number(x) and x <= float_info.max / 2
            for x in (self.value, self.cost, self.failure_cost)
        ):
            raise ValueError('finite nonnegative common-unit inputs required')
        if type(self.eligible) is not bool or type(self.mandatory) is not bool:
            raise ValueError('eligibility and mandatory flags must be boolean')


def recommend(candidates, backend, *, authorised_project, now, rng: Random, explore=0.2):
    now = _utc(now)
    if type(explore) not in (int, float) or not 0 <= explore <= 1:
        raise ValueError('invalid exploration probability')
    eligible = [c for c in candidates if c.eligible and c.context.project == authorised_project]
    if any(c.mandatory for c in eligible):
        eligible = [c for c in eligible if c.mandatory]
    if not eligible:
        return None
    estimates = {
        context: estimate(backend.read(context, authorised_project=authorised_project), now=now)
        for context in dict.fromkeys(candidate.context for candidate in eligible)
    }
    scored = [(candidate, estimates[candidate.context]) for candidate in eligible]
    def utility(pair):
        c,e = pair
        return e.probability*c.value-c.cost-(1-e.probability)*c.failure_cost
    if rng.random() < explore:
        min_n = min(e.effective_n for _,e in scored)
        return rng.choice([c for c,e in scored if e.effective_n == min_n])
    best = max(utility(p) for p in scored)
    return rng.choice([c for c,e in scored if utility((c,e)) == best])
