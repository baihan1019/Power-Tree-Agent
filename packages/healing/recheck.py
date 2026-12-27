"""Infer a single passive deviation from a trusted simulated case, then audit regression."""

from decimal import Decimal

from packages.simulation.transient import FAULTS, deck


def locate(ir, vin, observed, locked=()):
    expected = deck(ir, vin).splitlines()
    actual = observed.splitlines()
    if len(actual) != len(expected):
        raise ValueError("STRUCTURE_CHANGED")
    changes = [(a, b) for a, b in zip(expected, actual, strict=True) if a != b]
    if len(changes) != 1:
        raise ValueError("NOT_SINGLE_FAULT")
    clean, changed = (line.split() for line in changes[0])
    if len(clean) != 4 or len(changed) != 4 or clean[:3] != changed[:3]:
        raise ValueError("CONNECTION_CHANGED")
    ref = clean[0]
    if ref in locked:
        raise ValueError("LOCKED")
    codes = {r: code for code, (r, _) in FAULTS.items()}
    if ref not in codes:
        raise ValueError("UNSUPPORTED_ROLE")
    a, b = Decimal(changed[-1]), Decimal(clean[-1])
    if not a.is_finite() or a <= 0 or a == b or (ref[0] in "CL" and a > b):
        raise ValueError("INVALID_DEVIATION")
    return {
        "fault": codes[ref],
        "ref": ref,
        "fromSI": str(a),
        "toSI": str(b),
        "replacement": ir["identities"][ref]["lcscId"],
        "replacementMPN": ir["identities"][ref]["mpn"],
    }


def audit(before, after):
    def faults(m):
        bad = {k for k in ("light", "full", "return") if not m[k]["inside"]}
        for k in ("rise", "fall"):
            if m[k]["deviationV"] > 0.25:
                bad.add(k + "_V")
            if m[k]["recoverMs"] is None or m[k]["recoverMs"] > 1:
                bad.add(k + "_T")
        return bad

    old, new = faults(before), faults(after)
    return {
        "removed": sorted(old - new),
        "introduced": sorted(new - old),
        "remaining": sorted(old & new),
        "beforePeakV": max(before[k]["deviationV"] for k in ("rise", "fall")),
        "afterPeakV": max(after[k]["deviationV"] for k in ("rise", "fall")),
        "modelWindowPass": not new,
        "deviceRelease": False,
    }
