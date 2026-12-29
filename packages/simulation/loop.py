"""Small-signal model of the local PWM surrogate, not TI's internal compensation."""

import cmath
import json
import math

from packages.planner.tree import DEFAULT, solve
from packages.simulation.bias import corner_uf


def gain(hz, side, series, load_w, delay, *, cff_pf=6600, uf=None, trim=3740):
    s = 2j * math.pi * hz
    # A half-cycle PWM delay and a sensitivity run with one full cycle.
    h = cmath.exp(-s * delay / 500000)
    top = 100000 * (1 + side * 0.0005) + trim * (1 + side * 0.01)
    zt = 1 / (1 / top + s * cff_pf * 1e-12 * (1 + side * 0.05))
    rb = 14000 * (1 - side * 0.0005)
    beta = rb / (zt + rb)
    zc = 0.01 + s * 1e-9 + 1 / (s * (float(corner_uf(side)) if uf is None else uf) * 1e-6)
    # DC current sinks have zero incremental admittance. Parallel boost
    # approximated as constant input power. Cascade LDO isolates the bus.
    y = 1 / zc + 1 / (zt + rb) + s * (1e-6 if series else 5.7e-6) - (0 if series else load_w / 25)
    zl = 0.12 + s * 47e-6 * (1 + side * 0.2)
    return (20 + 30000 / (s + 1e-6)) * beta * h / (1 + (zl + 1.5 * h) * y)


def sweep(side, series, load_w, delay, *, cff_pf=6600, uf=None, trim=3740):
    uf = float(corner_uf(side)) if uf is None else uf
    unity = []
    phase = []
    last = None
    # Cut off at the switching Nyquist frequency. No extrapolation.
    for i in range(1801):
        f = 0.1 * (2500000 ** (i / 1800))
        v = gain(f, side, series, load_w, delay, cff_pf=cff_pf, uf=uf, trim=trim)
        db = 20 * math.log10(abs(v))
        p = math.degrees(cmath.phase(v))
        if last:
            f0, a, b = last
            p += 360 * round((b - p) / 360)
            if (a > 0) != (db > 0):
                t = -a / (db - a)
                unity.append({"hz": f0 * (f / f0) ** t, "pmDeg": 180 + b + t * (p - b)})
            if (b > -180) != (p > -180):
                t = (-180 - b) / (p - b)
                phase.append({"hz": f0 * (f / f0) ** t, "gmDB": -a - t * (db - a)})
        last = f, db, p
    ok = (
        len(unity) == 1
        and unity[0]["pmDeg"] >= 45
        and unity[0]["hz"] <= 50000
        and bool(phase)
        and all(x["gmDB"] >= 6 for x in phase)
    )
    return {
        "side": side,
        "delayCycles": delay,
        "effectiveUF": (float(corner_uf(side)) if uf is None else uf),
        "unity": unity,
        "phase": phase,
        "passed": ok,
    }


def analyze(fields=DEFAULT, topology="parallel"):
    if topology not in ("parallel", "cascade"):
        raise ValueError("LOOP_TOPOLOGY")
    data = solve(fields, topology)
    load = float(data["fields"]["boostMA"]) * 0.012 / 0.8
    cases = [sweep(s, topology == "cascade", load, d) for s in (-1, 0, 1) for d in (0.5, 1)]
    return {
        "model": "linearized PWM surrogate",
        "fields": data["fields"],
        "topology": topology,
        "cases": cases,
        "passed": all(c["passed"] for c in cases),
        "productionReady": False,
    }


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2))
