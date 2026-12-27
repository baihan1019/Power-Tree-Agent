"""Independent DC audit of a selected network, using exact fractions."""

from decimal import Decimal, localcontext
from fractions import Fraction as F
from itertools import product

from packages.engineering.buck import CTX


def display(x):
    with localcontext(CTX):
        return format(Decimal(x.numerator) / Decimal(x.denominator), "f")


def review(design, snapshot, data):
    items = data["selection"]["items"]
    result = data["result"]
    if result["request"]["selectionId"] != data["bom"]["selectionId"]:
        raise ValueError("SELECTION_DRIFT")
    if len({x["refdes"] for x in items}) != len(items):
        raise ValueError("DUPLICATE_REFERENCE")
    by_id = {x.id: x for x in snapshot.products}
    groups = {}
    for x in items:
        p = by_id[x["productId"]]
        if x["part"] != p.part.model_dump():
            raise ValueError("IDENTITY_DRIFT")
        if x["fit"] == "FIT":
            groups.setdefault(x["role"], []).append(p)
    metrics = {s["metric"]: F(s["result"]["value"]) for s in result["steps"] if s["result"]}
    if "fbError" not in metrics:
        return None
    req = design.requirements
    target = F(req.loads[0].voltage.value)
    limit = target * F(req.loads[0].tolerance)
    temperatures = [F(req.ambient.min.value), F(req.ambient.max.value)] if req.ambient else [F(25)]
    arms = ["Rtop"] + (["Rtrim"] if "Rtrim" in groups else []) + ["Rbottom"]
    values = []
    for ta in temperatures:
        choices = []
        for role in arms:
            (part,) = groups[role]
            coefficient = part.rating("tempco", "ppm/K")
            if coefficient is None:
                return None
            error = F(part.tolerance) + F(coefficient) * abs(ta - 25) / 1000000
            choices.append([F(part.nominal.value) * (1 + sgn * error) for sgn in (-1, 1)])
        # Independent transcription of SLVSD26C §5.5, VIN = 12 V only.
        for vf, *res in product([F(581, 1000), F(611, 1000)], *choices):
            values.append(vf * sum(res) / res[-1])
    lo, hi = min(values), max(values)
    worst = max(abs(lo - target), abs(hi - target))
    for metric, expected in [("vLow", lo), ("vHigh", hi), ("fbError", worst / target)]:
        if abs(metrics[metric] - expected) > F(1, 10**30):
            raise ValueError("DIVIDER_AUDIT_FAILED")
    if (worst > limit) != any(i["code"] == "FB_TOLERANCE" for i in result["issues"]):
        raise ValueError("VERDICT_DRIFT")
    banks = {}
    for choice in result["choices"]:
        role = choice["role"]
        if role not in ("Cin", "Cout", "Cff"):
            continue
        total = sum(F(x.nominal.value) for x in groups[role])
        if total != F(choice["nominal"]["value"]):
            raise ValueError("BANK_DRIFT")
        if role == "Cff":
            continue
        required = F(choice["theoretical"]["value"])
        banks[role] = {
            "nominalF": display(total),
            "strictMinF": display(required),
            "retentionMin": display(required / total),
            "effectiveF": choice["effective"]["value"] if choice["effective"] else None,
        }
    return {
        "dcVerdict": "PASS" if worst <= limit else "FAIL",
        "testVinV": "12",
        "samples": len(values),
        "lowV": display(lo),
        "highV": display(hi),
        "worst": display(worst / target),
        "limit": req.loads[0].tolerance,
        "remainingV": display(limit - worst),
        "symmetricRippleCeilingVpp": display(max(F(0), 2 * (limit - worst))),
        "banks": banks,
        "series": "Rtrim" in groups,
    }


def land_pattern(rows, selection):
    # TPS54202 SLVSD26C, PDF page 29, DDC0006A. Rotate the example by 90°.
    key = next(i for i in selection["items"] if i["role"] == "IC")
    (record,) = [m for r in rows if r["id"] == key["part"]["lcscId"] for m in r["list"]]
    pads = {x["padNumber"]: x for x in record["pads"]}
    if key["part"]["mpn"] != "TPS54202DDCR" or len(pads) != 6:
        raise ValueError("PACKAGE_SCOPE")

    def mm(pin, attr):
        return Decimal(str(pads[str(pin)][attr])) * Decimal("0.0254")

    dimensions = {
        "pitch": ("0.95", [abs(mm(i, "x") - mm(i + 1, "x")) for i in [1, 2, 4, 5]]),
        "rowSpacing": ("2.7", [abs(mm(i, "y") - mm(7 - i, "y")) for i in [1, 2, 3]]),
        "padWidth": ("0.6", [mm(i, "width") for i in range(1, 7)]),
        "padLength": ("1.1", [mm(i, "height") for i in range(1, 7)]),
    }
    return {
        "reference": "TI SLVSD26C PDF p29 DDC0006A example, 4214841/E",
        "state": "REVIEW_REQUIRED",
        "footprint": record["footprint"]["uuid"],
        "unit": "mm",
        "dimensions": {
            k: {
                "reference": ref,
                "actual": list(map(str, values)),
                "maxAbsDelta": str(max(abs(x - Decimal(ref)) for x in values)),
            }
            for k, (ref, values) in dimensions.items()
        },
    }
