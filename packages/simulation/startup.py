"""Zero-state startup with three voltage-dependent loads and 5 ms soft start."""

import json
from decimal import Decimal as D

from packages.planner.tree import DEFAULT, solve
from packages.simulation.chips import _simulate
from packages.simulation.joint import TARGETS, _deck
from packages.simulation.recipes import capacity


def cold_deck(f, series, vin, pf, uf, *, bank=False):
    lines = []
    for line in _deck(f, series, vin, pf, uf, bank=bank).splitlines():
        if line.startswith(".ic"):
            continue
        if line.startswith("Vsrc"):
            line = f"Vsrc vin 0 PWL(0 0 100u {vin})\nVss ss 0 PWL(0 0 100u 0 5.1m 1)"
        elif line.startswith("Bcontrol"):
            line = "Bcontrol ctl 0 V=min(.96,max(0,(4.99*v(ss)+20*(.596*v(ss)-v(bfb))-1.5*i(L1)+v(integ))/max(1,v(vin))))"
        elif line.startswith("Bi "):
            line = "Bi 0 integ I=30000*(.596*v(ss)-v(bfb))"
        elif line.startswith("Bswitch"):
            line = "Bswitch sw1 0 V=min(1,50*v(ctl))* v(vin)*.5*(1+tanh(150*(v(ctl)-v(ramp))))"
        elif line.startswith("I"):
            node = line.split()[1]
            ma = f[{"v5": "directMA", "v33": "ldoMA", "out": "boostMA"}[node]]
            line = f"Rload{node} {node} 0 {D(str(TARGETS[node])) * 1000 / D(ma)}"
        elif line.startswith(".tran"):
            line = ".tran 60n 7m"
        lines.append(line)
    return "\n".join(lines) + "\n"


def startup(fields, series, vin, pf, uf, *, bank=False):
    if (
        type(series) is not bool
        or type(vin) not in (int, D)
        or not D(vin).is_finite()
        or (pf, uf) not in [(1500, "4.7"), (2200, "4.7"), (3300, "4.7")]
    ):
        raise ValueError("STARTUP_INPUT")
    topology = "cascade" if series else "parallel"
    plan = solve(fields, topology)
    fields = plan["fields"]
    candidate = plan["candidates"][0]
    if (
        candidate["errors"]
        or candidate["warnings"]
        or not 9 <= D(fields["minV"]) <= vin <= D(fields["maxV"]) <= 16
    ):
        raise ValueError("STATIC_BLOCK")
    if pf == 3300:
        from packages.simulation.recipes import recheck

        recheck(fields, series)
    measures = {}
    for name, target in TARGETS.items():
        measures.update(
            {
                name + "initial": f"find v({name}) at=1u",
                name + "max": f"max v({name})",
                name + "rise": f"when v({name})={target * 0.9} rise=1",
                name + "min": f"min v({name}) from=6m to=6.99m",
                name + "final": f"find v({name}) at=6.99m",
            }
        )
    measures.update(i1="max i(L1)", i2="max i(L2)")
    data = _simulate(cold_deck(fields, series, vin, int(pf), uf, bank=bank), measures, timeout=360)
    errors = [
        n
        for n, v in TARGETS.items()
        if abs(data[n + "initial"]) > 0.05
        or data[n + "max"] > 1.05 * v
        or data[n + "min"] < 0.95 * v
        or abs(data[n + "final"] - v) > 0.03 * v
    ]
    if data["i1"] >= 2.5 or data["i2"] > 0.45:
        errors.append("CURRENT")
    return {
        "vin": str(vin),
        "metrics": data,
        "errors": errors,
        "passed": not errors,
        "fields": fields,
        "topology": topology,
        "cffPF": pf,
        "coutUF": capacity(bank),
        "c8UF": uf,
        "productionReady": False,
        "model": "PWM surrogate + TI TLV75533P + TI TPS61040; resistive loads",
    }


if __name__ == "__main__":
    print(json.dumps(startup(DEFAULT, False, 12, 2200, "4.7"), indent=2))
