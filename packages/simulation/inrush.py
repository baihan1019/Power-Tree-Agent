"""Separate the input ramp from the output-bank soft start."""

import itertools
import json
from decimal import Decimal as D

from packages.planner.tree import DEFAULT, clean
from packages.simulation.bias import POINTS, effective
from packages.simulation.chips import _simulate


def charge_uc():
    # Approximate dQ/dV with the vendor's small-signal capacitance.
    pts = [(x, effective(x)) for x, _ in POINTS if x <= 5]
    return sum((v - u) * (a + b) / 2 for (u, a), (v, b) in itertools.pairwise(pts))


def screen(fields=DEFAULT):
    f = clean(fields)
    lo, hi = D(f["minV"]), D(f["maxV"])
    if not 9 <= lo <= hi <= 16:
        raise ValueError("RAMP_DOMAIN")
    cases = []
    for v in sorted({lo, hi, (lo + hi) / 2}):
        for us in (100, 250):
            peak = D("26.4") * v / us * (1 - (-D(us) / D("1.32")).exp())
            cases.append({"vin": str(v), "rampUs": us, "inputPeakA": float(peak), "passed": peak <= 2})
    q = charge_uc()
    return {
        "cases": cases,
        "limitA": 2,
        "cinUF": 26.4,
        "seriesOhm": 0.05,
        "minLinearRampUs": float(hi * D("26.4") / 2),
        "typicalChargeUC": float(q),
        "typicalMeanA": float(q / 5000),
        "upperMeanA": 211 * 5 / 5000,
        "passed": all(x["passed"] for x in cases if x["rampUs"] == 100),
        "productionReady": False,
    }


def verify():
    report = screen()
    for x in report["cases"]:
        deck = f"""Input ramp before controller enable
Vsrc vin 0 PWL(0 0 {x["rampUs"]}u {x["vin"]})
Rcin vin ci 50m
Cin ci 0 26.4u
.tran 20n 300u 0 20n
.end
"""
        x["spicePeakA"] = -_simulate(deck, {"srcmin": "min i(Vsrc)"})["srcmin"]
        if abs(x["spicePeakA"] - x["inputPeakA"]) > 0.001:
            raise ValueError("RC_MISMATCH")
    return report


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
