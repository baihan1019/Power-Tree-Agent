"""Fixed BOM groups; no electrical or manufacturing release."""

from decimal import Decimal as D

from packages.simulation.inrush import screen
from packages.simulation.joint import study
from packages.simulation.loop import analyze
from packages.simulation.recipes import GROUPS
from packages.simulation.robust import check
from packages.simulation.startup import startup

MIN_MARGIN_MV = 40


def optimize(fields, topology):
    trials = []
    # Evaluate the higher-margin bank first. Other candidates remain eligible
    # only when they meet the same worst-case margin.
    for key in sorted(GROUPS, key=lambda g: g != "wide"):
        pf, uf = GROUPS[key]
        extra = {"bank": "wide"} if key == "wide" else {"bank": True} if key == "buffered" else {}
        result = study(fields, topology, pf, uf, **extra)
        metrics = [x["metrics"] for x in result["corners"]]
        margin = min(min(m["v5low"] - 4.75, 5.25 - m["v5high"]) for m in metrics)
        result.update(group=key, marginMV=round(1000 * margin, 4))
        trials.append(result)
        if key == "wide":
            result.update(loop=analyze(fields, topology), inrush=screen(fields))
        if not result["passed"] or margin * 1000 < MIN_MARGIN_MV:
            continue
        stress = check(fields, topology, key)
        result["stress"] = stress
        runs = stress["corners"]
        limits = {str(D(fields[k])) for k in ("minV", "maxV")}
        expected = {(D(v), side) for v in limits for side in (0, -1, 1)}
        if (
            not stress["passed"]
            or len(runs) != len(expected)
            or {(D(c["vin"]), c["side"]) for c in runs} != expected
            or any(c["errors"] or not c.get("metrics") for c in runs)
        ):
            continue
        points = [x["metrics"] for x in runs + stress.get("reviews", [])]
        worst = min(min(x["v5low"] - 4.75, 5.25 - x["v5high"]) for x in points)
        result["stressMarginMV"] = round(worst * 1000, 4)
        if key == "wide" and (not result["loop"]["passed"] or not result["inrush"]["passed"]):
            continue
        if result["stressMarginMV"] < 10:
            continue
        if pf == 3300:
            vin = min(D(fields["maxV"]), max(D(12), D(fields["minV"])))
            result["cold"] = startup(fields, topology == "cascade", vin, pf, uf, **extra)
            if not result["cold"]["passed"]:
                continue
        return {"selected": key, "trials": trials, "productionReady": False}
    return {"selected": None, "trials": trials, "productionReady": False}
