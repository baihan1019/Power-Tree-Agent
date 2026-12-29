"""TPS259570DSG behavioral screening, TI SLVSE57C tables 5-7 and equations 3-4."""

import json

from packages.simulation.chips import _simulate
from packages.simulation.compensate import optimize
from packages.simulation.startup import DEFAULT, TARGETS, cold_deck

SOURCE = "https://www.ti.com/lit/ds/symlink/tps2595.pdf"
# Historical 2 ms fixture is retained only for comparison.
PINS = {
    "1": "dvdt",
    "2": "uvlo",
    "3": "raw",
    "4": "raw",
    "5": "vin",
    "6": "flt_nc",
    "7": "ilm",
    "8": "0",
    "PAD": "0",
}
CD_PF = 3900
R_ILM = 1780


def stage(vin, limit=1.09, fast=False, *, rate=None):
    if vin not in (9, 12, 16) or limit not in (1.09, 1.17, 1.24):
        raise ValueError("EFUSE_DOMAIN")
    # Ramp starts after source reaches nominal plus assumed 335 us enable delay.
    # Additional +20% slew sensitivity is an assumption, not a TI bound.
    rate = rate or 42000 / (CD_PF * (0.95 if fast else 1)) * (1.2 if fast else 1)
    return f"""Vsrc raw 0 PWL(0 0 100u {vin})
Cpre raw 0 100n
Ruv1 raw uvlo 100k
Ruv2 uvlo 0 22k
Rdc dvdt 0 1G
Cdvdt dvdt 0 {CD_PF}p
Rilm ilm 0 {R_ILM}
* behavioral eFuse, no thermal shutdown, instantaneous clamp
Btarget target 0 V=min(v(raw),max(0,(time-435u)*{1000 * rate}))
Bpass raw vin I=v(uvlo)>1.27 ? min({limit},max(0,(v(target)-v(vin))/.053)) : 0
Rleak vin 0 10meg
Rcin vin ci 50m
Cin ci 0 26.4u"""


def design():
    return {
        "part": "TPS259570DSG",
        "pins": PINS,
        "source": SOURCE,
        "sequencer": "external BUCK_EN at 2 ms",
        "branches": [
            ["Ruv1", "raw", "uvlo", "100k"],
            ["Ruv2", "uvlo", "0", "22k"],
            ["Cpre", "raw", "0", "100n"],
            ["Cdvdt", "dvdt", "0", f"{CD_PF}p"],
            ["Rilm", "ilm", "0", str(R_ILM)],
            ["Cin", "vin", "0", "22u"],
        ],
        "nominalLimitA": 2000 / R_ILM + 0.04,
        "nominalSlewVms": 42000 / CD_PF,
        "productionReady": False,
    }


def overload(vin, limit):
    # Force a 2 ohm overload after precharge. Numerical clamp check only.
    deck = (
        "input limit check\n"
        + stage(vin, limit, True)
        + """
Btest vin 0 I=v(vin)*min(.5,max(0,(time-.002)*50000))
.save i(Vsrc) v(vin)
.tran 1u 2.1m 0 1u
.end
"""
    )
    r = _simulate(
        deck,
        {
            "inrush": "min i(vsrc) from=0 to=1.99m",
            "ready": "find v(vin) at=1.99m",
            "overload": "min i(vsrc) from=2.02m to=2.09m",
        },
    )
    return {
        "vin": vin,
        "limitA": limit,
        "metrics": r,
        "passed": 0 < -r["inrush"] < 2
        and r["ready"] >= 0.98 * vin
        and abs(-r["overload"] - limit) < 0.005,
    }


def coupled(vin, row=None, *, fields=DEFAULT, series=False):
    row = row or optimize()["proposal"]
    uf = row["bank"]["chargeEnvelopeUF"]
    net = cold_deck(fields, series, vin, 3300, "4.7", bank="wide")
    head = net[net.index("Vsrc") : net.index("Vramp")]
    # Return PWM input power to the protected bus so C_in can buffer pulses.
    net = net.replace(
        head,
        stage(vin)
        + """
Vss ss 0 PWL(0 0 2m 0 7m 1)
Vsense sw1 ls 0
Bdraw vin 0 I=max(0,i(Vsense)*v(sw1)/max(1,v(vin)))
""",
    )
    for a, b in [
        ("L1 sw1 ln", "L1 ls ln"),
        ("103.74k", f"{100 + row['trimOhm'] / 1000}k"),
        ("6600p", f"{2 * row['eachPF']}p"),
        ("211u", f"{uf}u"),
        ("60n 7m", "60n 9m"),
        (" @cout[i]", " v(raw)"),
    ]:
        if net.count(a) != 1:
            raise ValueError("EFUSE_DRIFT")
        net = net.replace(a, b)
    return net, row


def run(vin, row=None, *, design_case=None):
    start = 2.0
    if design_case is None:
        net, row = coupled(vin, row)
    else:
        from packages.simulation.enable import RC, timing

        f = design_case["fields"]
        if not float(f["minV"]) <= vin <= float(f["maxV"]):
            raise ValueError("COLD_DOMAIN")
        net, row = coupled(
            vin, design_case["proposal"], fields=f, series=design_case["topology"] == "cascade"
        )
        start = timing(vin)["enableMS"]
        # Integrate SS only while the physical EN network is high.
        net = (
            net.replace(
                "Vss ss 0 PWL(0 0 2m 0 7m 1)",
                RC
                + """
Bpull 0 en I=v(vin)>.01 ? (v(en)>1.21 ? 2.25u : .7u) : 0
Bss 0 soft I=v(en)>1.21 ? 200u : 0
Css soft 0 1u
Rsoft soft 0 1G
Blimit ss 0 V=min(1,max(0,v(soft)))
""",
            )
            .replace(".save v(out)", ".save v(en) v(out)")
            .replace("60n 9m", f"60n {start + 7.05}m")
        )
    measures = {
        "srcmin": "min i(vsrc)",
        "enabled": "find v(vin) at=2m",
        "peak1": "max i(L1)",
        "peak2": "max i(L2)",
    }
    for node in TARGETS:
        measures[node + "max"] = f"max v({node})"
        measures[node + "min"] = f"min v({node}) from=8m to=8.99m"
        measures[node + "end"] = f"find v({node}) at=8.99m"
        measures[node + "initial"] = f"find v({node}) at=1u"
    if design_case is not None:
        measures.update(
            enrise="when v(en)=1.21 rise=1",
            enabled="find v(vin) when v(en)=1.21 rise=1",
            enmax="max v(en)",
            enmin=f"min v(en) from={start + 0.1}m to={start + 7}m",
        )
        for n in TARGETS:
            measures[n + "min"] = f"min v({n}) from={start + 6}m to={start + 6.99}m"
            measures[n + "end"] = f"find v({n}) at={start + 6.99}m"
    m = _simulate(net, measures, timeout=600)
    errors = [
        n
        for n, t in TARGETS.items()
        if abs(m[n + "initial"]) > 0.05
        or m[n + "min"] < 0.95 * t
        or m[n + "max"] > 1.05 * t
        or abs(m[n + "end"] - t) > 0.03 * t
    ]
    if design_case is not None and (
        abs(m["enrise"] * 1000 - start) > 0.05 or m["enmax"] >= 5.5 or m["enmin"] < 1.19
    ):
        errors.append("ENABLE")
    if not 0 < -m["srcmin"] <= 2 or m["enabled"] < 0.98 * vin or m["peak1"] >= 2.5 or m["peak2"] > 0.45:
        errors.append("INPUT_OR_CURRENT")
    return {
        "vin": vin,
        "metrics": m,
        "errors": errors,
        "passed": not errors,
        "proposal": row,
        "enable": "RC" if design_case else "legacy",
        "topology": design_case["topology"] if design_case else "parallel",
        "fields": design_case["fields"] if design_case else DEFAULT,
        "productionReady": False,
        "source": SOURCE,
        "model": "TPS259570 behavioral + PWM buck + TI branches",
    }


if __name__ == "__main__":
    import argparse

    from packages.simulation.protected import CASCADE, select_design

    parser = argparse.ArgumentParser()
    parser.add_argument("vin", type=int, choices=(9, 12, 16))
    parser.add_argument("--cascade", action="store_true")
    args = parser.parse_args()
    design_case = select_design(CASCADE, "cascade") if args.cascade else select_design()
    print(json.dumps(run(args.vin, design_case=design_case), indent=2))
