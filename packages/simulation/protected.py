"""Three-rail draft. Keep the existing ±3% static limit, including trim drift."""

from decimal import Decimal as D

from packages.planner.tree import DEFAULT, solve
from packages.simulation.compensate import optimize
from packages.simulation.enable import timing
from packages.simulation.recipes import recheck

CASCADE = DEFAULT | {"ldoMA": "60", "boostMA": "15"}


def select_design(fields=DEFAULT, topology="parallel", each_pf=None):
    if topology not in ("parallel", "cascade"):
        raise ValueError("PROTECTED_TOPOLOGY")
    series = topology == "cascade"
    plan = solve(fields, topology)
    f = plan["fields"]
    c = plan["candidates"][0]
    if c["errors"] or c["warnings"] or not 9 <= D(f["minV"]) <= D(f["maxV"]) <= 16:
        raise ValueError("PROTECTED_RANGE")
    if D(c["sourceA"]) * D("1.2") > D("1.09"):
        raise ValueError("EFUSE_HEADROOM")
    # Parallel E96 shunt, both arms 1% with the same drift allowance.
    trim = D(4020) * 66500 / 70520
    checked = recheck(f, series, trim / 1000)
    result = optimize(trim=float(trim), fields=f, series=series)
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
    if each_pf is not None:
        if (
            each_pf not in (3300, 2200, 1500)
            or row["bank"]["count"] != 6
            or row["eachPF"] != 3300
            or D(f["directMA"]) != 800
            or not D(f["minV"]) <= 12 <= D(f["maxV"])
        ):
            raise ValueError("TI_BENCH_RANGE")
        row = next((r for r in options if r["bank"] == row["bank"] and r["eachPF"] == each_pf), None)
        if row is None:
            raise ValueError("TI_LOOP_BLOCKED")
    delays = [timing(float(v), s) for v in sorted({D(f["minV"]), D(f["maxV"])}) for s in (-1, 0, 1)]
    if not all(d["passed"] for d in delays):
        raise ValueError("EN_WINDOW")
    result.update(
        autoEnable={
            "parts": {"R11": "100k", "R12": "22k", "C21": "330n"},
            "cases": delays,
            "earliestMS": min(d["enableMS"] for d in delays),
            "latestMS": max(d["enableMS"] for d in delays),
        },
        proposal=row | {"shuntCode": "C23225", "shuntOhm": 66500},
        checked=checked,
        requiredUF=str(needed),
        fields=f,
        topology=topology,
        simulation="NOT_RUN",
    )
    return result
