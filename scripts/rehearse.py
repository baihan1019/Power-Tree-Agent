"""Run deterministic fault injections against synthetic objects only."""

import json
import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from packages.circuit_ir.diagnostic import project
from packages.components.service import run
from packages.guardrails.rehearsal import (
    TARGET,
    Plan,
    classify,
    fingerprint,
    preflight,
    resume,
    snapshot,
    start,
)


def reserve(root, plan, current):
    record = start(plan, TARGET, current, 1)
    with (root / "intent.json").open("xb") as f:
        f.write(record)
        f.flush()
        os.fsync(f.fileno())


def exercise():
    _, data = run(revised=True)
    model = project(data)
    objects = {"component:" + i["refdes"]: fingerprint(i) for i in model["instances"]}
    objects.update({"net:" + n["name"]: fingerprint(n) for n in model["nets"]})
    objects["mark:NC"] = fingerprint(model["nc"])
    base = {"foreign": "reserved"}
    plan = Plan.build(base, objects)
    cases = {}
    for label, candidate, target, current, age in [
        ("wrongProject", plan, replace(TARGET, project="other"), base, 0),
        ("userSession", plan, replace(TARGET, origin="USER"), base, 0),
        ("corruptBackup", replace(plan, backup=b"{}"), TARGET, base, 0),
        ("externalEdit", plan, TARGET, {"foreign": "edited"}, 0),
        ("expired", plan, TARGET, base, 900),
    ]:
        try:
            preflight(candidate, target, current, age)
        except ValueError as exc:
            cases[label] = str(exc)
        else:
            raise RuntimeError("Unsafe fixture preflight: " + label)
    partial = base | dict(plan.additions[:5])
    complete = plan.after
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "backup.json").write_bytes(plan.backup)
        reserve(root, plan, base)
        try:
            reserve(root, plan, base)
        except FileExistsError:
            cases["duplicateIntent"] = "FROZEN"
        else:
            raise RuntimeError("Second intent was accepted")
        (root / "partial.json").write_text(json.dumps(partial), encoding="utf8")
        intent = (root / "intent.json").read_bytes()
        restored = Plan.build(json.loads((root / "backup.json").read_bytes()), objects)
        if restored.stamp != plan.stamp:
            raise RuntimeError("Backup mismatch")
        cases["restart"] = resume(restored, intent)
        actual = json.loads((root / "partial.json").read_bytes())
        for label, before, after, stopped in [
            ("pending", base, base, False),
            ("unstable", base, complete, True),
            ("lateCompletion", complete, complete, True),
            ("noEffect", base, base, True),
            ("powerLoss", actual, actual, True),
            ("foreignChange", complete | {"foreign": "edited"}, complete | {"foreign": "edited"}, True),
        ]:
            cases[label] = classify(restored, intent, [snapshot(before, 1), snapshot(after, 2)], stopped)
        # Independent drill on a disposable copy only. Never modify partial.json.
        with (root / "shadow.json").open("xb") as copy:
            copy.write(restored.backup)
        if (
            fingerprint(json.loads((root / "shadow.json").read_bytes())) != plan.baseline
            or json.loads((root / "partial.json").read_bytes()) != partial
        ):
            raise RuntimeError("Copy mismatch")
        cases["shadowRestore"] = "COPY_VERIFIED"
    replay = Plan.build(complete, objects)
    cases["replay"] = preflight(replay, TARGET, complete, 0)
    expected = {
        "duplicateIntent": "FROZEN",
        "wrongProject": "TARGET",
        "userSession": "TARGET",
        "corruptBackup": "BACKUP",
        "externalEdit": "DRIFT",
        "expired": "EXPIRED",
        "restart": "WRITE_UNKNOWN",
        "pending": "UNKNOWN",
        "unstable": "UNKNOWN",
        "lateCompletion": "COMPLETE",
        "noEffect": "UNCHANGED",
        "powerLoss": "PARTIAL",
        "foreignChange": "UNKNOWN",
        "shadowRestore": "COPY_VERIFIED",
        "replay": "NOOP",
    }
    if cases != expected:
        raise RuntimeError(cases)
    return {
        "kind": "FIXTURE_ONLY",
        "liveWrite": False,
        "readbackVerified": False,
        "selectionId": model["selectionId"],
        "bomStatus": data["bom"]["status"],
        "baseline": plan.baseline,
        "expected": fingerprint(complete),
        "partial": fingerprint(partial),
        "fixtureStamp": plan.stamp,
        "changes": dict(plan.additions),
        "cases": cases,
    }


if __name__ == "__main__":
    print(json.dumps(exercise(), indent=2, sort_keys=True))
