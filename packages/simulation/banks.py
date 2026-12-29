"""1210 bank screening using Samsung typical DC bias curves, not guaranteed limits."""

import json
from decimal import Decimal as D
from itertools import pairwise

from packages.simulation.bias import POINTS, SOURCE

# 120 Hz, 0.5 Vrms. Retain the positive peak and local interpolation knots.
PARTS = {
    "C2932477": ("CL32A476KOJNNNE", 47, 16, 10, SOURCE, POINTS),
    "C23742": (
        "CL32A107MPVNNNE",
        100,
        10,
        20,
        "https://product.samsungsem.com/mlcc/CL32A107MPVNNN.do",
        tuple(
            (D(str(x)), D(str(y)))
            for x, y in (
                (0.4, 0.555913),
                (4.67795, -52.480866),
                (4.7808, -53.411497),
                (4.88785, -54.347786),
                (5, -55.297376),
                (5.11605, -56.256177),
                (5.2344, -57.213992),
                (5.35535, -58.169303),
            )
        ),
    ),
}


def bank(code, count):
    if code not in PARTS or type(count) is not int or not 1 <= count <= 6:
        raise ValueError("BANK_DOMAIN")
    mpn, uf, rating, tol, url, points = PARTS[code]

    def cap(delta, side):
        return float((uf * count * (100 + delta) * (100 + side * tol) / 10000).quantize(D(".000001")))

    def at(side):
        v = D(5) - D(side) / 4
        for (x, a), (z, b) in pairwise(points):
            if x <= v <= z:
                return cap(a + (b - a) * (v - x) / (z - x), side)
        raise ValueError("BIAS_RANGE")

    return {
        "code": code,
        "mpn": mpn,
        "source": url,
        "count": count,
        "nominalUF": uf * count,
        "ratedV": rating,
        "tolerancePct": tol,
        "lowUF": at(-1),
        "typicalUF": at(0),
        "highUF": at(1),
        "chargeEnvelopeUF": cap(max(y for _, y in points), 1),
        "typicalCurveOnly": True,
    }


def select(min_uf=95, max_charge_uf=320, max_count=6):
    if not (
        0 < min_uf <= max_charge_uf < float("inf") and type(max_count) is int and 1 <= max_count <= 6
    ):
        raise ValueError("BANK_CONSTRAINTS")
    rows = [bank(k, n) for k in PARTS for n in range(1, max_count + 1)]
    feasible = [r for r in rows if r["lowUF"] >= min_uf and r["chargeEnvelopeUF"] <= max_charge_uf]

    def cost(r):
        return r["count"], r["chargeEnvelopeUF"], -r["lowUF"], -r["ratedV"]

    def dominates(a, b):
        return cost(a) != cost(b) and all(x <= y for x, y in zip(cost(a), cost(b)))

    front = [r for r in feasible if not any(dominates(a, r) for a in feasible)]
    return {"front": sorted(front, key=cost), "evaluated": rows, "productionReady": False}


if __name__ == "__main__":
    print(json.dumps(select(), indent=2))
