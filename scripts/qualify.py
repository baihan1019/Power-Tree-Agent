"""Audit real TB2 evidence locally. The originals never enter Git."""

import json
from hashlib import sha256
from pathlib import Path

from packages.circuit_ir.diagnostic import project
from packages.components.service import run


def assess(folder):
    readings = folder / "measurements.csv"
    if readings.is_symlink() or (readings.exists() and readings.stat().st_size > 131072):
        raise ValueError("UNSAFE_CSV")
    text = readings.read_text(encoding="utf-8-sig") if readings.is_file() else ""
    _, data = run(revised=True, readings=text)
    projected = project(data)
    bench = data["bench"]
    raw = folder / "raw"
    hashes = set()
    if raw.is_dir() and not raw.is_symlink() and not raw.is_junction():
        for p in raw.iterdir():
            if not p.is_symlink() and p.is_file() and 0 < p.stat().st_size <= 67108864:
                hashes.add(sha256(p.read_bytes()).hexdigest())
    missing = [r["case"] for r in bench["rows"] if r["source"] not in hashes]
    items = data["selection"]["items"]
    reasons = [i["code"] for i in data["bom"]["issues"] if i["blocking"]]
    if missing:
        reasons.append("RAW_EVIDENCE_MISSING")
    if bench["counts"]["PASS"] != 36:
        reasons.append("MEASUREMENTS_INCOMPLETE")
    if data["padAudit"]["state"] != "PASS":
        reasons.append("FOOTPRINT_REVIEW")
    if data["bom"]["status"] != "LOCKED":
        reasons.append("UNLOCKED")
    if any(data["bom"][k] != "PASS" for k in ("identity", "edaMapping", "electrical")):
        reasons.append("BOM_UNVERIFIED")
    if not data["result"]["converged"]:
        reasons.append("NOT_CONVERGED")
    return {
        "selection": projected["selectionId"],
        "verdict": "BLOCKED" if reasons else "REVIEW_REQUIRED",
        "blocking": sorted(set(reasons)),
        "counts": bench["counts"],
        "missingRaw": missing,
        "failures": {r["case"]: r["failed"] for r in bench["rows"] if r["failed"]},
        "instances": len(items),
        "uniqueBindings": len({i["binding"]["deviceUuid"] for i in items}),
        "rawMatched": 36 - len(missing),
        "canWrite": False,
    }


if __name__ == "__main__":
    print(json.dumps(assess(Path("work/qualification")), indent=2))
