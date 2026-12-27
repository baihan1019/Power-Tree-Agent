"""Pure fault model. No approval, EDA adapter, filesystem or execution capability."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def fingerprint(value):
    return hashlib.sha256(encode(value)).hexdigest()


@dataclass(frozen=True)
class Context:
    project: str = "fixture-project"
    page: str = "fixture-page"
    session: str = "fixture-session"
    version: str = "fixture-v1"
    root: str = "fixture-root"
    policy: str = "fixture-only"
    revision: str = "fixture-rev"
    origin: str = "ASSISTANT"
    local: bool = True
    isolated: bool = True


TARGET = Context()


@dataclass(frozen=True)
class Plan:
    backup: bytes
    baseline: str
    additions: tuple[tuple[str, str], ...]

    @classmethod
    def build(cls, base, desired):
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in base.items()):
            raise ValueError("INVALID_BASE")
        additions = []
        for key, value in desired.items():
            if not re.fullmatch(r"(?:component|net|mark):[A-Z][A-Z0-9_]{0,63}", key) or not isinstance(
                value, str
            ):
                raise ValueError("INVALID_CHANGE")
            if key in base:
                if base[key] != value:
                    raise ValueError("COLLISION")
            else:
                additions.append((key, value))
        return cls(encode(base), fingerprint(base), tuple(sorted(additions)))

    @property
    def base(self):
        return json.loads(self.backup)

    @property
    def after(self):
        return self.base | dict(self.additions)

    @property
    def stamp(self):
        return fingerprint([asdict(TARGET), self.baseline, self.additions])


def preflight(plan, target, current, age):
    if target != TARGET or target.local is not True or target.isolated is not True:
        raise ValueError("TARGET")
    if type(age) is not int or not 0 <= age < 900:
        raise ValueError("EXPIRED")
    try:
        restored = plan.base
    except (ValueError, TypeError) as exc:
        raise ValueError("BACKUP") from exc
    if fingerprint(restored) != plan.baseline or not isinstance(restored, dict):
        raise ValueError("BACKUP")
    if fingerprint(current) != plan.baseline:
        raise ValueError("DRIFT")
    if Plan.build(restored, dict(plan.additions)) != plan:
        raise ValueError("INVALID_CHANGE")
    return "READY_FIXTURE" if plan.additions else "NOOP"


def _journal(plan):
    return encode({"kind": "FIXTURE_ONLY", "state": "WRITE_UNKNOWN", "stamp": plan.stamp})


def start(plan, target, current, age):
    if preflight(plan, target, current, age) == "NOOP":
        raise ValueError("NOOP")
    return _journal(plan)


def resume(plan, intent):
    if intent != _journal(plan) or not plan.additions:
        raise ValueError("JOURNAL")
    preflight(plan, TARGET, plan.base, 0)
    return "WRITE_UNKNOWN"


@dataclass(frozen=True)
class Sample:
    seq: int
    disk: bytes
    derived: bytes
    target: Context = TARGET


def snapshot(state, seq):
    return Sample(seq, encode(state), encode(state))


def classify(plan, intent, samples, stopped):
    """Classify only. No outcome here grants a retry or unlock."""
    resume(plan, intent)
    if stopped is not True or len(samples) < 2:
        return "UNKNOWN"
    a, b = samples[-2:]
    if a.target != TARGET or b.target != TARGET or not 0 < a.seq < b.seq:
        return "UNKNOWN"
    if not (a.disk == a.derived == b.disk == b.derived):
        return "UNKNOWN"
    if b.disk == plan.backup:
        return "UNCHANGED"
    if b.disk == encode(plan.after):
        return "COMPLETE"
    try:
        current = json.loads(b.disk)
    except (ValueError, TypeError):
        return "UNKNOWN"
    if (
        not isinstance(current, dict)
        or not all(isinstance(v, str) for v in current.values())
        or encode(current) != b.disk
    ):
        return "UNKNOWN"
    if plan.base.items() <= current.items() and current.items() < plan.after.items():
        return "PARTIAL"
    return "UNKNOWN"
