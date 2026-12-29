"""TPS54202 draft selection. No claims about bias, stability or procurement."""

import re
from decimal import Decimal as D
from decimal import localcontext

from packages.engineering import frozen, snapshots
from packages.engineering.buck import CTX
from packages.engineering.math_buck import cripple, cstep, feedback, ripple
from packages.planner.tree import NUM, fmt

TABLE = "56ac4c94724a548fe98304eb4567dc2f17e0cfbee4ed0e392e12d92859965f78"


# Verified 50 V C0G parts with identical 30-unit pin span, per capacitor.
CAPS = {
    "39": ("C1666", "0603CG390J500NT", "39pF"),
    "100": ("C1635", "0603CG101J500NT", "100pF"),
    "470": ("C36252", "0603CG471J500NT", "470pF"),
    "1000": ("C1636", "0603CG102J500NT", "1nF"),
}


def select(target, lo, hi, ma):
    if not isinstance(target, str) or not re.fullmatch(NUM, target):
        raise ValueError("OUTPUT_NUMBER")
    with localcontext(CTX):
        vo = D(target)
        if not D("1.2") <= vo <= 6 or not 200 <= ma <= 1100 or not 9 <= lo <= hi <= 16:
            raise ValueError("OUTPUT_RANGE")
        profile, policy = snapshots()
        spec = {s["key"]: s for s in profile["specs"]}

        def val(key, corner="typ"):
            return D(spec[key][corner]["value"])

        refs = tuple(val("vref", k) for k in ("min", "typ", "max"))
        rows = {D(n): (code, mpn, label) for n, code, mpn, label in frozen("r0603", TABLE)}
        policy.update(seriesTop=[D(100000), D(3400)], armDelta=(D(".0005"), D(".01")))
        choices = [
            (score, window) for score, window in feedback(vo, refs, D(".01"), policy) if score[-1] in rows
        ]
        if not choices:
            raise ValueError("NO_DIVIDER")
        score, (low, nom, high) = min(choices)
        if score[0] > D(".05"):
            raise ValueError("DIVIDER_TOLERANCE")
        r = score[-1]
        code, mpn, label = rows[r]
        hz = val("fs", "min")
        ton = low / hi / val("fs", "max")
        if ton < val("tonMin") or high >= lo:
            raise ValueError("DUTY")
        # The peak of Vout*(1-Vout/Vin) may lie inside the interval.
        di = ripple(hi, max(low, min(hi / 2, high)), D("47e-6") * D(".8"), hz)
        current = ma / 1000
        peak = current + di / 2
        required = max(cstep(current - D(".1"), hz, vo * D(".05")), cripple(di, hz, vo * D(".01")))
        if (
            peak >= val("switchLimit", "min")
            or current >= val("valleyLimit", "min")
            or required > D("44e-6")
        ):
            raise ValueError("POWER_STAGE_LIMIT")
        return {
            "targetV": fmt(vo),
            "lowV": fmt(low),
            "nominalV": fmt(nom),
            "highV": fmt(high),
            "errorPercent": fmt(score[0] * 100),
            "r2Ohm": fmt(r),
            "code": code,
            "mpn": mpn,
            "label": label,
            "peakA": fmt(peak),
            "rippleA": fmt(di),
            "requiredEffectiveUF": fmt(required * 1000000),
            "minOnNs": fmt(ton * 10**9),
            "selectedInductorUH": "47",
            "nominalCoutUF": "44",
            "electrical": "UNKNOWN",
            "productionReady": False,
            "unresolved": ["CAP_BIAS", "ESR", "FB_BIAS", "THERMAL", "LOOP", "STOCK"],
        }
