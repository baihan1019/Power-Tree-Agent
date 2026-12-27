"""Verify native netlist against the locked TB2 candidate before packaging."""

from collections import Counter

from packages.circuit_ir.candidate import compile_tb2
from packages.circuit_ir.tb2_sheet import build


def audit(result):
    parts = compile_tb2()["identities"]
    pins = {}
    seen = set()
    for component in result["net"]["components"].values():
        props = component["props"]
        ref = props["Designator"]
        if ref not in parts or ref in seen:
            raise ValueError("REFERENCE " + ref)
        seen.add(ref)
        item = parts[ref]
        if (
            (props["Supplier Part"], props["Manufacturer Part"], props["Supplier Footprint"])
            != (item["lcscId"], item["mpn"], item["package"])
            or not props["Footprint"]
            or not props["Symbol"]
        ):
            raise ValueError("BINDING " + ref)
        for number, pin in component["pinInfoMap"].items():
            if number != pin["number"]:
                raise ValueError("PIN_NUMBER " + ref)
            pins[ref + "." + number] = pin["net"]
    expected = build()["pins"]
    expected["U1.5"] = ""
    if seen != set(parts) or pins != expected:
        diff = sorted(key for key in pins.keys() | expected.keys() if pins.get(key) != expected.get(key))
        raise ValueError("NETLIST " + ",".join(diff))
    warnings = Counter()
    for finding in result["drc"]:
        if finding["type"] != "warn" or finding["rule"] != "ATTRMATCHCODE":
            raise ValueError("DRC " + finding["rule"])
        warnings[finding["rule"]] += 1
    return {
        "status": "DRAFT_ONLY",
        "productionReady": False,
        "components": len(seen),
        "connectedPins": sum(bool(v) for v in pins.values()),
        "nets": len(set(pins.values()) - {""}),
        "warnings": dict(warnings),
    }
