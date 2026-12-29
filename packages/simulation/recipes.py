"""Fixed three-rail BOM recipes; 3300 pF identifies the complete damped variant."""

from decimal import Decimal as D

from packages.planner.tree import boost

GROUPS = {
    "base": (39, "1"),
    "feedforward": (1000, "1"),
    "coupled": (1500, "4.7"),
    "reserve": (2200, "4.7"),
    "damped": (3300, "4.7"),
    "buffered": (3300, "4.7"),
    "wide": (3300, "4.7"),
}


def capacity(bank):
    if bank == "wide":
        return 188
    if type(bank) is not bool:
        raise ValueError("BANK")
    return 88 if bank else 44


def recheck(fields, series, trim_k=D("3.74")):
    # Use the full transient input envelope. R3 drift allowance 200 ppm/K
    # is a scenario assumption over 0..50 C, not a supplier guarantee.
    voltages = []
    for sign, ref in [(-1, D(".581")), (1, D(".611"))]:
        precise = sign * D(".00075")
        top = 100 * (1 + precise) + trim_k * (1 + sign * D(".015"))
        voltages.append(ref * (1 + top / (14 * (1 - precise))))
    if voltages[0] < D("4.85") or voltages[1] > D("5.15"):
        raise ValueError("TRIM_TOLERANCE")
    lo, hi = (D("3.135"), D("3.465")) if series else (D("4.75"), D("5.25"))
    cases = {}
    for uh in ("17.6", "22", "26.4"):
        b = boost(lo, hi, D(12), D(fields["boostMA"]) / 1000, inductance=D(uh) / 1000000)
        if b["errors"]:
            raise ValueError("DAMPED_" + b["errors"][0])
        cases[uh] = b
    return {"staticEnvelope": list(map(str, voltages)), "boostByUH": cases, "productionReady": False}
