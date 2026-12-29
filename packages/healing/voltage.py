"""Bounded search over physical C4/C6 pairs. Never edits user projects."""

import tempfile
from decimal import Decimal as D
from pathlib import Path

from packages.circuit_ir.candidate import compile_tb2
from packages.circuit_ir.native_design import plan
from packages.engineering.variable import CAPS
from packages.simulation.transient import MODEL, _bench


def _net(sheet, vin):
    calc = sheet["calculation"]
    target = D(calc["targetV"])
    amps = D(sheet["request"]["load_ma"]) / 1000
    parts = {i["refdes"]: i["value"] for i in compile_tb2()["ir"]["instances"]}
    values = {k: D(v["value"]) for k, v in parts.items() if v}
    values["R2"] = D(calc["r2Ohm"])
    values["C4"] = values["C6"] = D(calc["cffPF"]) * D("1e-12")
    values["C12"] = values["C1"]
    lines = [
        "Variable Buck - averaged study only",
        MODEL.replace("5*v(ramp)", f"{target}*v(ramp)"),
        f"Vin vin 0 {vin}",
        f"Iload vout 0 PWL(0 0 1m 0.1 3m 0.1 3.01m {amps} 5.01m {amps} 5.02m 0.1 7m 0.1)",
    ]
    for item in sheet["parts"]:
        ref = item["ref"]
        pins = [sheet["pins"][ref + "." + n] for n in ("123456" if ref == "U1" else "12")]
        nodes = " ".join({"GND": "0", "NC": "en"}.get(n, n.lower()) for n in pins)
        lines.append(f"XU1 {nodes} study" if ref == "U1" else f"{ref} {nodes} {values[ref]:e}")
    return "\n".join(lines + [".options filetype=ascii", ".save v(vout)", ".tran 1u 7m 0 1u", ".end", ""])


def optimize(options):
    original = plan(**options)
    if original["kind"] != "VARIABLE_DRAFT" or original["request"]["cff_pf"] != "39":
        raise ValueError("BASELINE_REQUIRED")
    request = original["request"]
    lo, hi = D(request["min_v"]), D(request["max_v"])
    corners = sorted({lo, hi, (hi + lo) / 2})
    trials = []
    with tempfile.TemporaryDirectory() as temp:
        for pf in CAPS:
            sheet = plan(**(request | {"cff_pf": pf}))
            results = []
            for vin in corners:
                target = float(request["output_v"])
                case = _bench(_net(sheet, vin), str(vin), Path(temp), None, target)
                m = case["metrics"]
                ok = m["withinStudyLimits"] and m["start"]["maxV"] <= 1.05 * target
                results.append({"vin": str(vin), "points": case["points"], "passed": ok, "metrics": m})
            passed = all(x["passed"] for x in results)
            trials.append(
                {
                    "pf": pf,
                    "code": CAPS[pf][0],
                    "corners": results,
                    "passed": passed,
                    "worstV": max(
                        x["metrics"][event]["deviationV"] for x in results for event in ("rise", "fall")
                    ),
                }
            )
            if passed:
                break
    return {
        "trials": trials,
        "selectedPF": pf if passed else None,
        "deviceVerdict": "UNKNOWN",
        "status": ("BASELINE_PASS" if pf == "39" else "MODEL_PASS") if passed else "BLOCKED",
        "productionReady": False,
    }
