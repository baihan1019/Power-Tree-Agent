"""Independent rational arithmetic, without imports from solver math."""

from fractions import Fraction as F
from itertools import product


def audit(result, design, plan):
    def check(ok, reason):
        if not ok:
            raise ValueError(reason)

    def close(a, b):
        check(abs(a - b) <= max(abs(b), 1) * F("1e-30"), "numeric mismatch")

    parts = {c.role: F(c.nominal.value) for c in result.choices if c.nominal}
    steps = {(s.cornerId, s.metric): F(s.result.value) for s in result.steps if s.result}
    metrics = {s.metric: F(s.result.value) for s in result.steps if s.result}
    a, b = parts["Rtop"], parts["Rbottom"]
    req = design.requirements
    dt = max(abs(F(t.value) - 25) for t in (req.ambient.min, req.ambient.max)) if req.ambient else 0
    tol = F(plan["rTol"]) + F(plan["ppm"]) * dt / 1000000
    vs = [
        F(ref) * (1 + a * (1 + u * tol) / (b * (1 + v * tol)))
        for ref, u, v in product(["0.581", "0.611"], [-1, 1], [-1, 1])
    ]
    vo = F(req.loads[0].voltage.value)
    close(metrics["vLow"], min(vs))
    close(metrics["vHigh"], max(vs))
    close(metrics["fbError"], max(abs(x / vo - 1) for x in vs))
    check(
        (metrics["fbError"] > F(req.loads[0].tolerance))
        == any(i.code == "FB_TOLERANCE" for i in result.issues),
        "feedback verdict",
    )
    check(parts["L"] * (1 - F(plan["lTolerance"])) >= metrics["lMin"], "inductor tolerance")
    check(len(result.corners) == len(result.budgets) > 0, "corner coverage")
    count = 0
    for c in result.corners:
        i, vin = F(c.iout.value), F(c.vin.value)
        v, hz, ind = (F(c.overrides[k].value) for k in ("vo", "fs", "L"))
        di = v * (1 - v / vin) / hz / ind
        close(steps[c.id, "idealInput"], i * v / vin)
        if i <= max(di / 2, F("0.3")):
            check((c.id, "iPeak") not in steps, "light-load misuse")
            continue
        close(steps[c.id, "iPeak"], (2 * i + di) / 2)
        close(steps[c.id, "iValley"], (2 * i - di) / 2)
        close(steps[c.id, "iRms"] ** 2, i * i + di * di / 12)
        count += 1
    return {"checkedCCM": count, "feedbackExtremes": len(vs), "corners": len(result.corners)}
