"""Fixed BOM groups; no electrical or manufacturing release."""

from packages.simulation.joint import study

GROUPS = {
    "base": (39, "1"),
    "feedforward": (1000, "1"),
    "coupled": (1500, "4.7"),
    "reserve": (2200, "4.7"),
}
MIN_MARGIN_MV = 40


def optimize(fields, topology):
    trials = []
    for key, (pf, uf) in GROUPS.items():
        result = study(fields, topology, pf, uf)
        metrics = [x["metrics"] for x in result["corners"]]
        margin = min(min(m["v5low"] - 4.75, 5.25 - m["v5high"]) for m in metrics)
        result.update(group=key, marginMV=round(1000 * margin, 4))
        trials.append(result)
        if result["passed"] and margin * 1000 >= MIN_MARGIN_MV:
            return {"selected": key, "trials": trials, "productionReady": False}
    return {"selected": None, "trials": trials, "productionReady": False}
