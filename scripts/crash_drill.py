"""Crash and reopen a disposable local fixture. Does not drive an EDA editor."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from packages.circuit_ir.candidate import compile_tb2
from packages.guardrails.rehearsal import Plan, classify, fingerprint, resume, snapshot
from scripts.rehearse import reserve

# This isolated child has no editor handles and only creates a new file in cwd.
WRITER = """
import json,os,sys
state=json.load(sys.stdin)
with open("partial.json","xb") as stream:
    stream.write(json.dumps(state).encode())
    stream.flush()
    os.fsync(stream.fileno())
os._exit(71)
"""


def drill():
    c = compile_tb2()
    objects = {"component:" + item["refdes"]: fingerprint(item) for item in c["ir"]["instances"]}
    objects.update({"net:" + net["name"]: fingerprint(net) for net in c["ir"]["nets"]})
    objects["mark:NC"] = fingerprint(c["ir"]["noConnects"])
    plan = Plan.build({"foreign": "untouched"}, objects)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        backup = root / "original.json"
        backup.write_bytes(plan.backup)
        if backup.read_bytes() != plan.backup:
            raise RuntimeError("BACKUP")
        reserve(root, plan, plan.base)
        partial = plan.base | dict(plan.additions[:5])
        child = subprocess.run(
            [sys.executable, "-I", "-S", "-c", WRITER],
            cwd=root,
            input=json.dumps(partial).encode(),
            timeout=15,
            check=False,
        )
        if child.returncode != 71:
            raise RuntimeError("UNEXPECTED_EXIT")
        journal = (root / "intent.json").read_bytes()
        restored = Plan.build(json.loads(backup.read_bytes()), objects)
        frozen = resume(restored, journal)
        try:
            reserve(root, restored, restored.base)
        except FileExistsError:
            pass
        else:
            raise RuntimeError("DUPLICATE")
        reads = [snapshot(json.loads((root / "partial.json").read_bytes()), i) for i in (1, 2)]
        outcome = classify(restored, journal, reads, child.returncode == 71)
        if outcome != "PARTIAL" or frozen != "WRITE_UNKNOWN":
            raise RuntimeError("UNSAFE_RETRY")
        with (root / "recovered.json").open("xb") as f:
            f.write(backup.read_bytes())
            f.flush()
            os.fsync(f.fileno())
        if (root / "recovered.json").read_bytes() != plan.backup or json.loads(
            (root / "partial.json").read_bytes()
        ) != partial:
            raise RuntimeError("RESTORE")
    return {
        "scope": "LOCAL_JSON_ONLY",
        "childExit": child.returncode,
        "restart": frozen,
        "reconciliation": outcome,
        "newCopyVerified": True,
        "partialPreserved": True,
        "duplicateBlocked": True,
        "expectedTotal": len(plan.additions),
        "applied": len(partial) - 1,
        "edaVerified": False,
    }


if __name__ == "__main__":
    print(json.dumps(drill(), indent=2))
