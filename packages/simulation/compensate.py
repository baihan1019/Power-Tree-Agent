"""Search actual C4/C6 pairs, preserving the wide design's divider and snubber."""

import json
from decimal import Decimal

from packages.simulation.banks import select
from packages.simulation.bias import corner_uf
from packages.simulation.joint import DEFAULT, _deck, _measure
from packages.simulation.loop import sweep
from packages.simulation.robust import _stress

PAIRS = {680: "C327426", 1000: "C1636", 1500: "C880279", 2200: "C2991172", 3300: "C190576"}
KEYS = ("lowUF", "typicalUF", "highUF")


def optimize(max_charge_uf=320, *, trim=4020, fields=DEFAULT, series=False):
    rows = []
    for b in select(max_charge_uf=max_charge_uf)["front"]:
        for pf, code in PAIRS.items():
            cases = [
                sweep(s, series, float(fields["boostMA"]) * 0.015, d, trim=trim, cff_pf=2 * pf, uf=b[k])
                for s, k in enumerate(KEYS, -1)
                for d in (0.5, 1)
            ]
            rows.append(
                {
                    "bank": b,
                    "trimOhm": trim,
                    "trimCode": "C23040",
                    "eachPF": pf,
                    "eachCode": code,
                    "minPM": min((u["pmDeg"] for c in cases for u in c["unity"]), default=None),
                    "minGM": min((u["gmDB"] for c in cases for u in c["phase"]), default=None),
                    "minHz": min((u["hz"] for c in cases for u in c["unity"]), default=None),
                    "loopPassed": all(c["passed"] for c in cases),
                }
            )
    # Reserve another five degrees, prefer stronger feedforward for load steps.
    eligible = [r for r in rows if r["loopPassed"] and r["minPM"] >= 50]
    best = max(eligible, key=lambda r: (r["eachPF"], -r["bank"]["count"], r["minHz"]), default=None)
    return {
        "proposal": best,
        "screen": rows,
        "productionReady": False,
        "model": "cascade PWM linearized" if series else "parallel PWM linearized",
    }


def transient_deck(row, vin, side, *, fields=DEFAULT, series=False):
    if vin not in (9, 16) or side not in (-1, 0, 1) or row["eachPF"] not in PAIRS:
        raise ValueError("COMPENSATION_DOMAIN")
    base = _deck(fields, series, vin, 3300, "4.7", bank="wide")
    net = _stress(base, side, 3300, "4.7")
    factor = 1 + Decimal(side) * Decimal(".05")
    old = Decimal(100) * (1 + side * Decimal(".0005"))
    k = 1 + side * Decimal(".01")
    for a, b in (
        (
            f"Rtop v5 bfb {old + Decimal('3.74') * k}k",
            f"Rtop v5 bfb {old + Decimal(str(row['trimOhm'])) / 1000 * k}k",
        ),
        (f"Cff v5 bfb {6600 * factor}p", f"Cff v5 bfb {2 * row['eachPF'] * factor}p"),
        (f"Cout nCout 0 {corner_uf(side)}u", f"Cout nCout 0 {row['bank'][KEYS[side + 1]]}u"),
    ):
        if net.count(a) != 1:
            raise ValueError("COMPENSATION_DRIFT")
        net = net.replace(a, b)
    return net


def refine(row, runs, **context):
    from packages.simulation.precision import strict

    limiting = min(runs, key=lambda x: x["marginMV"])
    v, s = int(limiting["vin"]), limiting["side"]
    return strict(transient_deck(row, v, s, **context), v, s)


def validate(result=None):
    result = optimize() if result is None else result
    row = result["proposal"]
    if not row:
        return result
    context = {"fields": result.get("fields", DEFAULT), "series": result.get("topology") == "cascade"}
    runs = []
    for side in (-1, 1):
        for vin in (9, 16):
            run = _measure(transient_deck(row, vin, side, **context), vin)
            m = run["metrics"]
            run["marginMV"] = 1000 * min(m["v5low"] - 4.75, 5.25 - m["v5high"])
            runs.append(run | {"side": side})
    refined = refine(row, runs, **context)
    ok = all(not r["errors"] and r["marginMV"] >= 10 for r in runs)
    verified = len(refined) == 2 and all(
        not r["errors"] and r["metrics"]["v5low"] >= 4.76 and r["metrics"]["v5high"] <= 5.24
        for r in refined
    )
    return result | {"runs": runs, "refined": refined, "transientPassed": ok and verified}


if __name__ == "__main__":
    import sys

    print(json.dumps(validate() if "--validate" in sys.argv else optimize(), indent=2))
