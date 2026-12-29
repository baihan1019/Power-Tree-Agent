"""Warm-start three-rail study. Only X2 and X3 are vendor models."""

import json
from decimal import Decimal as D

from packages.planner.tree import DEFAULT, solve
from packages.simulation.chips import OPTIONS, _simulate
from packages.simulation.recipes import GROUPS, capacity, recheck

TARGETS = {"v5": 5, "v33": 3.3, "out": 12}


def loads(node, ma):
    high = D(ma) / 1000
    low = high / 5
    return f"I{node} {node} 0 PWL(0 {low} 300u {low} 310u {high} 600u {high} 610u {low})"


def _deck(f, series, vin, pf, uf, *, bank=False):
    feed = "v33" if series else "v5"
    damped = pf == 3300
    network = "Rsn sw ns 22\nLsn ns nx 1n\nCsn nx 0 1000p" if damped else ""
    return f"""Hybrid switching study
.include slim251a.inc
.include sbvm831.inc
Vsrc vin 0 {vin}
Vramp ramp 0 pulse(0 1 0 1.99u 10n 0 2u)
Bcontrol ctl 0 V=min(.96,max(.02,(4.99+20*(.596-v(bfb))-1.5*i(L1)+v(integ))/v(vin)))
Cint integ 0 1
Bi 0 integ I=30000*(.596-v(bfb))
Ri integ 0 1meg
Bswitch sw1 0 V=time<1n ? 5.016 : v(vin)*.5*(1+tanh(150*(v(ctl)-v(ramp))))
L1 sw1 ln 47u
Rd1 ln v5 .08
Cout v5 0 {capacity(bank)}u
Rtop v5 bfb {"103.74" if damped else "103.4"}k
Rbot bfb 0 14k
Cff v5 bfb {2 * pf}p
C7 v5 0 1u
C9 {feed} 0 4.7u
{loads("v5", f["directMA"])}
.ic V(v5)=5 V(v33)=3.3 V(out)=11.95 V(bfb)=.596 V(fb)=1.233 V(integ)=.38
X2 v5 0 v5 v33 nc TLV75533P_TRANS
C8 v33 0 {uf}u
{loads("v33", f["ldoMA"])}
X3 {feed} fb sw {feed} 0 TPS61040_TRANS
L2 {feed} lx {22 if damped else 10}u
Rd lx sw {".24" if damped else ".12"}
{network}
D1 sw out ss
.model ss D(Is=1u Rs=.1)
C10 out 0 10u
R4 out fb 100k
R5 fb 0 11.5k
C11 out fb 10p
{loads("out", f["boostMA"])}
{OPTIONS}
.save v(out) v(sw) v(v33) v(v5) v(sw1) i(L1) i(L2) {"i(Lsn)" if damped else ""}
.tran 60n 900u
.end
"""


def corner(f, series, vin, pf, uf, *, bank=False):
    return _measure(_deck(f, series, vin, pf, uf, bank=bank), vin)


def _measure(deck, vin, *, fine=False, strict_step=None, timeout=None):
    metrics = {}
    for node in TARGETS:
        for name, op in [("low", "min"), ("high", "max")]:
            metrics[node + name] = f"{op} v({node}) from=200u to=899u"
        metrics[node + "end"] = f"find v({node}) at=899u"
    for n, sw in enumerate(["sw1", "sw"], 1):
        metrics[f"sw{n}low"] = f"min v({sw}) from=300u to=600u"
        metrics[f"sw{n}high"] = f"max v({sw}) from=300u to=600u"
        metrics[f"peak{n}"] = f"max i(L{n}) from=200u to=899u"
    if "Rsn sw" in deck:
        metrics.update(
            snrms="rms i(Lsn) from=310u to=600u",
            snmin="min i(Lsn) from=200u to=899u",
            snmax="max i(Lsn) from=200u to=899u",
        )
    if strict_step is not None:
        if strict_step not in (25, 12.5) or deck.count("60n 900u") != 1 or not timeout:
            raise ValueError("STRICT_STEP")
        deck = deck.replace("60n 900u", f"{strict_step}n 900u 0 {strict_step}n")
    step = strict_step or (25 if fine else 60)
    try:
        if strict_step:
            r = _simulate(deck, metrics, timeout=timeout)
        else:
            r = _simulate(deck.replace("60n 900u", "25n 900u 0 25n") if fine else deck, metrics)
    except RuntimeError as exc:
        if strict_step or fine or str(exc) != "CHIP_NONCONVERGENCE":
            raise
        step = 30
        r = _simulate(deck.replace("60n 900u", "30n 900u 0 30n"), metrics)
    errors = []
    if "snrms" in r:
        r["snWattsBound"] = r["snrms"] ** 2 * 22.22
        if r["snWattsBound"] > 0.05:
            errors.append("SNUBBER_POWER")
    for node, target in TARGETS.items():
        if (
            r[node + "low"] < 0.95 * target
            or r[node + "high"] > 1.05 * target
            or abs(r[node + "end"] - target) > 0.03 * target
        ):
            errors.append(node)
    if r["sw1low"] > 1 or r["sw1high"] < float(vin) * 0.9 or r["sw2low"] > 1 or r["sw2high"] < 10:
        errors.append("SWITCH_ACTIVITY")
    if r["peak1"] >= 2.5 or r["peak2"] > 0.45:
        errors.append("CURRENT")
    return {"vin": str(vin), "stepNs": step, "metrics": r, "errors": errors}


def study(fields, topology, pf=39, uf="1", *, bank=False):
    if (pf, uf) not in GROUPS.values() or (bank and pf != 3300):
        raise ValueError("UNSUPPORTED_PARTS")
    data = solve(fields, topology)
    c = data["candidates"][0]
    f = data["fields"]
    lo, hi = D(f["minV"]), D(f["maxV"])
    if c["errors"] or c["warnings"] or not 9 <= lo <= hi <= 16:
        raise ValueError("STATIC_BLOCK")
    if pf == 3300:
        recheck(f, c["id"] == "cascade")
    runs = [
        corner(f, c["id"] == "cascade", v, int(pf), uf, bank=bank)
        for v in sorted({lo, hi, (lo + hi) / 2})
    ]
    return {
        "fields": f,
        "topology": c["id"],
        "cffPF": pf,
        "coutUF": capacity(bank),
        "c8UF": uf,
        "corners": runs,
        "passed": all(not x["errors"] for x in runs),
        "productionReady": False,
        "model": "PWM surrogate + TI TLV75533P + TI TPS61040",
    }


if __name__ == "__main__":
    print(json.dumps(study(DEFAULT, "parallel"), indent=2))
