from dataclasses import replace

import pytest

from packages.guardrails.rehearsal import (
    TARGET,
    Plan,
    Sample,
    classify,
    preflight,
    resume,
    snapshot,
    start,
)
from scripts.rehearse import exercise


@pytest.fixture
def plan():
    return Plan.build({"foreign": "keep"}, {"component:U1": "abc", "net:VIN": "def"})


@pytest.mark.parametrize("field", ["project", "page", "session", "version", "root", "revision", "policy"])
def test_target_context(plan, field):
    with pytest.raises(ValueError, match="TARGET"):
        preflight(plan, replace(TARGET, **{field: "unknown"}), plan.base, 0)


@pytest.mark.parametrize("context", [{"local": False}, {"isolated": False}, {"origin": "USER"}])
def test_ownership(plan, context):
    with pytest.raises(ValueError, match="TARGET"):
        preflight(plan, replace(TARGET, **context), plan.base, 0)


def test_backup(plan):
    with pytest.raises(ValueError, match="BACKUP"):
        preflight(replace(plan, backup=b"{}"), TARGET, plan.base, 0)


def test_collision():
    with pytest.raises(ValueError, match="COLLISION"):
        Plan.build({"component:U1": "foreign"}, {"component:U1": "ours"})


def test_stale(plan):
    for age in (-1, 900, 1000):
        with pytest.raises(ValueError, match="EXPIRED"):
            start(plan, TARGET, plan.base, age)
    with pytest.raises(ValueError, match="DRIFT"):
        start(plan, TARGET, {"foreign": "edited"}, 1)


def test_frozen_after_restart(plan):
    intent = start(plan, TARGET, plan.base, 1)
    assert resume(plan, intent) == "WRITE_UNKNOWN"
    with pytest.raises(ValueError):
        resume(plan, intent[:-2])
    with pytest.raises(ValueError):
        resume(Plan.build({}, {"net:GND": "different"}), intent)


@pytest.mark.parametrize(
    "state,expected",
    [
        ({"foreign": "keep"}, "UNCHANGED"),
        ({"foreign": "keep", "net:VIN": "def"}, "PARTIAL"),
        ({"foreign": "keep", "component:U1": "abc", "net:VIN": "def"}, "COMPLETE"),
        ({"foreign": "edited"}, "UNKNOWN"),
        ({"foreign": "keep", "net:VIN": "other"}, "UNKNOWN"),
        ({"foreign": "keep", "extra": "unexpected"}, "UNKNOWN"),
    ],
)
def test_reconcile(plan, state, expected):
    intent = start(plan, TARGET, plan.base, 1)
    samples = [snapshot(state, 1), snapshot(state, 2)]
    assert classify(plan, intent, samples, True) == expected
    assert classify(plan, intent, samples, False) == "UNKNOWN"
    assert classify(plan, intent, samples[:1], True) == "UNKNOWN"
    assert classify(plan, intent, samples[::-1], True) == "UNKNOWN"


def test_inconsistent_reads(plan):
    intent = start(plan, TARGET, plan.base, 1)
    a, b = snapshot(plan.base, 1), snapshot(plan.after, 2)
    for sample in (b, Sample(2, b.disk, a.derived), replace(a, seq=2, target=replace(TARGET, page="x"))):
        assert classify(plan, intent, [a, sample], True) == "UNKNOWN"


def test_rehearsal():
    report = exercise()
    assert report["kind"] == "FIXTURE_ONLY"
    assert report["liveWrite"] is False
    assert report["cases"]["replay"] == "NOOP"
    assert report["cases"]["lateCompletion"] == "COMPLETE"
    assert report["cases"]["powerLoss"] == "PARTIAL"
    assert report["cases"]["foreignChange"] == "UNKNOWN"
    assert report["cases"]["shadowRestore"] == "COPY_VERIFIED"
    assert len(report["changes"]) == 19


@pytest.mark.parametrize("raw", [b"not-json", b'{"foreign":"keep","new":[]}', b'{"x":NaN}', b"[]"])
def test_bad_snapshot(plan, raw):
    intent = start(plan, TARGET, plan.base, 1)
    assert classify(plan, intent, [Sample(1, raw, raw), Sample(2, raw, raw)], True) == "UNKNOWN"


def test_exclusive_intent(tmp_path, plan):
    from scripts.rehearse import reserve

    reserve(tmp_path, plan, plan.base)
    with pytest.raises(FileExistsError):
        reserve(tmp_path, plan, plan.base)
    assert resume(plan, (tmp_path / "intent.json").read_bytes()) == "WRITE_UNKNOWN"
