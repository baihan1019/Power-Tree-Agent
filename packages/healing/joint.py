"""Fixed BOM groups; no electrical or manufacturing release."""

from packages.simulation.joint import study

GROUPS = {"base": (39, "1"), "feedforward": (1000, "1"), "coupled": (1500, "4.7")}


def optimize(fields, topology):
    trials = []
    for key, (pf, uf) in GROUPS.items():
        result = study(fields, topology, pf, uf)
        trials.append(result)
        if result["passed"]:
            return {"selected": key, "trials": trials, "productionReady": False}
    return {"selected": None, "trials": trials, "productionReady": False}
