"""Verify native netlist against the locked TB2 candidate before packaging."""

from packages.circuit_ir.candidate import compile_tb2
from packages.circuit_ir.tb2_sheet import build


def audit(result, sheet=None):
    sheet = sheet or build()
    parts = compile_tb2()["identities"]
    if "C12.1" in sheet["pins"]:
        parts = parts | {"C12": parts["C1"]}
    if sheet["kind"] == "VARIABLE_DRAFT":
        calc = sheet["calculation"]
        parts = parts | {"R2": {"lcscId": calc["code"], "mpn": calc["mpn"], "package": "0603"}}
        for ref in ("C4", "C6"):
            parts[ref] = {"lcscId": calc["cffCode"], "mpn": calc["cffMpn"], "package": "0603"}
    if sheet["kind"] == "TREE_DRAFT":
        parts = {
            row["ref"]: {"lcscId": row["code"], "mpn": row["mpn"], "package": row["package"]}
            for row in sheet["calculation"]["candidates"][0]["bom"]
        }
    pins = {}
    seen = set()
    for component in result["net"]["components"].values():
        props = component["props"]
        ref = props["Designator"]
        if ref not in parts or ref in seen:
            raise ValueError("REFERENCE " + ref)
        seen.add(ref)
        item = parts[ref]
        if ref in sheet.get("changedValues", {}) and props.get("Value") != sheet["changedValues"][ref]:
            raise ValueError("TREE_VALUE " + ref)
        if (
            (props["Supplier Part"], props["Manufacturer Part"], props["Supplier Footprint"])
            != (item["lcscId"], item["mpn"], item["package"])
            or not props["Footprint"]
            or not props["Symbol"]
        ):
            raise ValueError("BINDING " + ref)
        if (
            sheet["kind"] == "VARIABLE_DRAFT"
            and ref in ("C4", "C6")
            and props["Value"] != sheet["calculation"]["cffLabel"]
        ):
            raise ValueError("CFF_VALUE")
        for number, pin in component["pinInfoMap"].items():
            if number != pin["number"]:
                raise ValueError("PIN_NUMBER " + ref)
            pins[ref + "." + number] = pin["net"]
    expected = dict(sheet["pins"])
    expected = {p: ("" if n == "NC" else n) for p, n in expected.items()}
    if seen != set(parts) or pins != expected:
        diff = sorted(key for key in pins.keys() | expected.keys() if pins.get(key) != expected.get(key))
        raise ValueError("NETLIST " + ",".join(diff))
    if result["drc"] != []:
        raise ValueError("DRC")
    return {
        "status": "DRAFT_ONLY",
        "productionReady": False,
        "components": len(seen),
        "connectedPins": sum(bool(v) for v in pins.values()),
        "nets": len(set(pins.values()) - {""}),
        "warnings": {},
    }
