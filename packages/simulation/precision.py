"""Convergence cross-check for the limiting switching transient."""

from subprocess import TimeoutExpired
from time import monotonic

from packages.simulation.chips import OPTIONS
from packages.simulation.joint import _measure


def strict(deck, vin, side):
    if deck.count(OPTIONS) != 1:
        raise ValueError("DECK_DRIFT")
    deadline = monotonic() + 240
    results = []
    for step in (25, 12.5):
        attempts = []
        for shunt in ("1e-14", "0", "5e-14"):
            options = OPTIONS.replace("reltol=.005", "reltol=.001 itl4=120").replace(
                "cshunt=1e-13", "cshunt=" + shunt
            )
            remaining = deadline - monotonic()
            if remaining < 1:
                result = {"errors": ["TIMEOUT"]}
                break
            try:
                result = _measure(
                    deck.replace(OPTIONS, options), vin, strict_step=step, timeout=min(90, remaining)
                )
                break
            except (RuntimeError, TimeoutExpired) as exc:
                reason = "TIMEOUT" if isinstance(exc, TimeoutExpired) else str(exc)
                result = {"errors": [reason]}
                attempts.append({"cshunt": shunt, "reason": reason})
                if reason not in ("TIMEOUT", "CHIP_NONCONVERGENCE"):
                    break
        results.append(
            dict(
                result,
                vin=str(vin),
                side=side,
                settings=f"reltol=.001 itl4=120 cshunt={shunt}",
                stepNs=step,
                retries=attempts,
            )
        )
        if result["errors"]:
            return results
    a, b = (p["metrics"] for p in results)
    delta = max(abs(a[k] - b[k]) for k in ("v5low", "v5high"))
    results[-1]["v5DeltaMV"] = delta * 1000
    if delta > 0.002:
        results[-1]["errors"].append("V5_STEP_SENSITIVITY")
    return results
