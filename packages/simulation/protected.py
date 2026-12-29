"""Parallel draft. Keep the existing ±3% static limit, including trim drift."""

from decimal import Decimal as D

from packages.planner.tree import DEFAULT, solve
from packages.simulation.compensate import optimize
from packages.simulation.recipes import recheck


def select_design(fields=DEFAULT):
    plan = solve(fields, "parallel")
    f = plan["fields"]
    c = plan["candidates"][0]
    if c["errors"] or c["warnings"] or not 9 <= D(f["minV"]) <= D(f["maxV"]) <= 16:
        raise ValueError("PROTECTED_RANGE")
    if D(c["sourceA"]) * D("1.2") > D("1.09"):
        raise ValueError("EFUSE_HEADROOM")
    # Parallel E96 shunt, both arms 1% with the same drift allowance.
    trim = D(4020) * 66500 / 70520
    checked = recheck(f, False, trim / 1000)
    result = optimize(trim=float(trim), fields=f)
    # Sizing proxy Q=C*dV: support a full bus step over 14.5 us at 100 mV.
    needed = D(c["busA"]) * 145
    options = [
        r
        for r in result["screen"]
        if r["loopPassed"]
        and r["minPM"] >= 50
        and D(str(r["bank"]["lowUF"])) >= needed
        and r["bank"]["code"] == "C2932477"
    ]
    if not options:
        raise ValueError("NO_PROTECTED_BANK")
    row = min(options, key=lambda r: (r["bank"]["count"], -r["eachPF"], -r["minPM"]))
    result.update(
        proposal=row | {"shuntCode": "C23225", "shuntOhm": 66500},
        checked=checked,
        requiredUF=str(needed),
        fields=f,
        topology="parallel",
        simulation="NOT_RUN",
    )
    return result
