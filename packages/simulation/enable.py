"""Cold-start RC timing from protected VIN. TI SLVSD26C tables 5.3 and 5.5."""

import json
import math

from packages.simulation.chips import _simulate
from packages.simulation.efuse import stage

SOURCE = "https://www.ti.com/lit/ds/symlink/tps54202.pdf"
RC = """R11 vin en 100k
R12 en 0 22k
C21 en 0 330n"""


def timing(vin, side=0):
    if not 9 <= vin <= 16 or side not in (-1, 0, 1):
        raise ValueError("EN_DOMAIN")
    # Sensitivities, not guaranteed bounds. Includes a 40% capacitance loss case.
    top = 100000 * (1 + 0.01 * side)
    bot = 22000 * (1 - 0.01 * side)
    cap = {-1: 198, 0: 330, 1: 363}[side]
    threshold = {-1: 1.10, 0: 1.21, 1: 1.28}[side]
    pull = {-1: 1.4, 0: 0.7, 1: 0}[side]
    rate = 42000 / 3900 * (1 + 0.2 * side)
    # Slower rise is more demanding for the early-enable guard.
    tau = cap * 1e-6 / (1 / top + 1 / bot)
    final = (vin / top + pull * 1e-6) / (1 / top + 1 / bot)
    rise = vin / rate
    slope = rate * bot / (top + bot)
    initial = pull * 1e-6 / (1 / top + 1 / bot)
    at_end = slope * (rise - tau * (1 - math.exp(-rise / tau))) + initial * (1 - math.exp(-rise / tau))
    if not at_end < threshold < final:
        raise ValueError("EN_WINDOW")
    delay = tau * math.log((final - at_end) / (final - threshold))
    peak = final + 1.55e-6 / (1 / top + 1 / bot)
    return {
        "vin": vin,
        "side": side,
        "capNF": cap,
        "thresholdV": threshold,
        "pullUA": pull,
        "top": top,
        "bottom": bot,
        "rate": rate,
        "readyMS": 0.435 + rise,
        "enableMS": 0.435 + rise + delay,
        "headroomMS": delay,
        "peakV": peak,
        "passed": delay > 0.1 and peak < 5.5 and final > 1.28,
    }


def check(vin, side):
    r = timing(vin, side)
    net = stage(vin, rate=r["rate"])
    deck = f"""EN screen
{net}
R11 vin en {r["top"]}
R12 en 0 {r["bottom"]}
C21 en 0 {r["capNF"]}n
Bpull 0 en I=v(vin)>0.01 ? {r["pullUA"]}u : 0
.save v(vin) v(en)
.tran 2u 18m 0 2u
.end
"""
    measured = _simulate(
        deck,
        {
            "enrise": f"when v(en)={r['thresholdV']} rise=1",
            "supply": f"find v(vin) when v(en)={r['thresholdV']} rise=1",
        },
    )
    diff = abs(measured["enrise"] * 1000 - r["enableMS"])
    return r | {
        "simulation": measured,
        "deltaMS": diff,
        "passed": r["passed"] and diff < 0.05 and measured["supply"] >= vin * 0.98,
    }


def screen():
    rows = [check(v, s) for v in (9, 12, 16) for s in (-1, 0, 1)]
    return {
        "cases": rows,
        "passed": all(x["passed"] for x in rows),
        "productionReady": False,
        "source": SOURCE,
    }


if __name__ == "__main__":
    print(json.dumps(screen(), indent=2))
