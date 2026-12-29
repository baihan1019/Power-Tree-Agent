"""Default parallel tree only. No EDA authorization or automatic BOM write."""

import json
from subprocess import TimeoutExpired

from packages.simulation import compensate, efuse, pspice


def assess(warm, cold, protection, native):
    row = warm.get("proposal")
    errors = []
    runs = warm.get("runs", [])
    refined = warm.get("refined", [])
    corners = {(str(v), s) for v in (9, 16) for s in (-1, 1)}
    complete = len(runs) == 4 and {(r["vin"], r["side"]) for r in runs} == corners
    if complete:
        worst = min(runs, key=lambda r: r["marginMV"])
        complete = (
            [r["stepNs"] for r in refined] == [25, 12.5]
            and all(not r["errors"] and r["marginMV"] >= 10 for r in runs)
            and all(
                not r["errors"]
                and r["vin"] == worst["vin"]
                and r["side"] == worst["side"]
                and r["metrics"]["v5low"] >= 4.76
                and r["metrics"]["v5high"] <= 5.24
                for r in refined
            )
            and refined[-1].get("v5DeltaMV", float("inf")) <= 2
        )
    if not complete or not row or not row["loopPassed"] or not warm.get("transientPassed"):
        errors.append("COMPENSATION")
    if (
        len(cold) != 3
        or {r["vin"] for r in cold} != {9, 12, 16}
        or any(not r["passed"] or r["proposal"] != row for r in cold)
    ):
        errors.append("STARTUP")
    if (
        len(protection) != 9
        or {(r["vin"], r["limitA"]) for r in protection}
        != {(v, i) for v in (9, 12, 16) for i in (1.09, 1.17, 1.24)}
        or not all(r["passed"] for r in protection)
    ):
        errors.append("INPUT_LIMIT")
    if native.get("simulation") != "COMPLETED" or not native.get("passed"):
        errors.append("NATIVE_STEP")
    return {"errors": errors, "passed": not errors, "productionReady": False}


def study():
    warm = compensate.validate()
    protection = [efuse.overload(v, i) for v in (9, 12, 16) for i in (1.09, 1.17, 1.24)]
    cold = []
    for v in (9, 12, 16):
        try:
            cold.append(efuse.run(v))
        except (TimeoutExpired, RuntimeError) as exc:
            cold.append({"vin": v, "passed": False, "errors": [type(exc).__name__]})
    native = pspice.run(step=True)
    return assess(warm, cold, protection, native) | {
        "design": efuse.design(),
        "warm": warm,
        "cold": cold,
        "protection": protection,
        "native": native,
    }


if __name__ == "__main__":
    print(json.dumps(study(), indent=2))
