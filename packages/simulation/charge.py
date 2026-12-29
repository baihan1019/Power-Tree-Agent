"""Time-domain charge audit for a specified linear output-voltage ramp."""

import json

from packages.simulation.bias import POINTS, effective
from packages.simulation.inrush import charge_uc


def trace():
    # Piecewise linear dQ/dV; integral is exact for the interpolant.
    pts = [(v, effective(v)) for v, _ in POINTS if v <= 5]
    profiles = []
    for upper in (False, True):
        previous = 0
        charge = 0
        samples = []
        for i, (v, c) in enumerate(pts):
            cap = 211 if upper else c
            if i:
                charge += (v - pts[i - 1][0]) * (cap + previous) / 2
            previous = cap
            samples.append(
                {
                    "ms": float(v),
                    "volts": float(v),
                    "chargeUC": float(charge),
                    "chargeCurrentA": float(cap) / 1000,
                }
            )
        if charge != (1055 if upper else charge_uc()):
            raise ValueError("CHARGE_INTEGRAL")
        profiles.append(
            {
                "model": "211uF bound" if upper else "typical curve",
                "peakA": max(x["chargeCurrentA"] for x in samples),
                "meanA": float(charge) / 5000,
                "samples": samples,
            }
        )
    return {
        "assumption": "linear 0 to 5 V over 5 ms, capacitor branch only",
        "profiles": profiles,
        "productionReady": False,
    }


if __name__ == "__main__":
    print(json.dumps(trace(), indent=2))
