"""Bounded offline recovery. A proposal cannot authorize an EDA change."""

from packages.simulation.transient import FAULTS


def search(initial, options, locked=False, converged=True, budget=3):
    history = []
    seen = {initial}
    stop = "BUDGET"
    if locked:
        stop = "LOCKED"
    elif not converged:
        stop = "MODEL_UNKNOWN"
    else:
        choices = iter(options)
        for attempt in range(1, min(3, budget) + 1):
            proposal = next(choices, None)
            if proposal is None:
                stop = "NO_ALTERNATIVE"
                break
            key, errors = proposal
            if key in seen:
                stop = "REPEATED"
                break
            seen.add(key)
            history.append({"round": attempt, "candidate": key, "errors": errors})
            if not errors:
                stop = "RECHECK_REQUIRED"
                break
    return {"stop": stop, "history": history, "accepted": False, "canWrite": False}


def repair(fault):
    if fault in FAULTS:
        return search(fault, [("M32_REFERENCE", [])])
    if fault == "CYCLE":
        return search(fault, [(fault, ["unchanged"])])
    if fault == "LIMIT":
        return search(fault, [(str(i), ["still out of range"]) for i in range(5)])
    if fault not in ("EMPTY", "LOCKED", "DIVERGED"):
        raise ValueError("UNSUPPORTED_FAULT")
    return search(fault, [], locked=fault == "LOCKED", converged=fault != "DIVERGED")
