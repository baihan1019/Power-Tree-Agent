"""One source of truth for the protected review draft, BOM and verified pin map."""

import csv
import io

from packages.circuit_ir.diagnostic import digest
from packages.simulation.protected import select_design

PARTS = {
    "U4": (
        115,
        655,
        "C1849463",
        "TPS259570DSGR",
        None,
        "DV_DT UVLO RAW RAW VIN NC ILM GND GND",
        "WSON-8-EP(2x2)",
    ),
    "J1": (335, 705, "C474881", "KF301-5.0-2P", None, "RAW GND", "插件,P=5mm"),
    "R11": (305, 630, "C25803", "0603WAF1003T5E", "100kΩ", "VIN BUCK_EN", "0603"),
    "R12": (425, 625, "C31850", "0603WAF2202T5E", "22kΩ", "BUCK_EN GND", "0603"),
    "C21": (535, 610, "C73142", "CL21B334KBFNNNE", "330nF", "BUCK_EN GND", "0805"),
    "R7": (240, 415, "C25803", "0603WAF1003T5E", "100kΩ", "RAW UVLO", "0603"),
    "R8": (330, 415, "C31850", "0603WAF2202T5E", "22kΩ", "UVLO GND", "0603"),
    "R9": (420, 415, "C22849", "0603WAF1781T5E", "1.78kΩ", "ILM GND", "0603"),
    "R10": (670, 600, "C23225", "0603WAF6652T5E", "66.5kΩ", "N_BUCK_FB_MID N_BUCK_FB", "0603"),
    "C17": (60, 415, "C30926", "0603B104K500NT", "100nF", "RAW GND", "0603"),
    "C18": (505, 415, "C190576", "0603CG332J500NT", "3.3nF", "DV_DT GND", "0603"),
    "C19": (580, 415, "C52152", "0603CG301J500NT", "300pF", "DV_DT GND", "0603"),
    "C20": (655, 415, "C52152", "0603CG301J500NT", "300pF", "DV_DT GND", "0603"),
}
CAPS = {
    3300: ("0603CG332J500NT", "3.3nF"),
    2200: ("0603CG222J500NT", "2.2nF"),
    1500: ("0603CG152J500NT", "1.5nF"),
}


def protected(fields, topology, each_pf=None):
    from .rails import tree

    design = select_design(fields, topology, each_pf)
    p = design["proposal"]
    bank = p["bank"]
    if bank["count"] not in (4, 5, 6) or p["eachPF"] not in CAPS or p["shuntCode"] != PARTS["R10"][2]:
        raise ValueError("UNBOUND_RECIPE")
    sheet = tree(fields, topology, "wide")
    sheet["request"]["joint_group"] = "protected" if each_pf is None else f"ti_{each_pf}"
    c = sheet["calculation"]["candidates"][0]
    c["dampedRecheck"] = design["checked"]
    c["buckRecheck"]["staticEnvelope"] = design["checked"]["staticEnvelope"]
    sheet["protection"] = design
    pins = sheet["pins"]
    pins["U1.5"] = "BUCK_EN"
    extra = PARTS.copy()
    for i in range(bank["count"] - 4):
        extra[f"C{15 + i}"] = (460 + i * 110, 95, bank["code"], bank["mpn"], "47uF", "VOUT GND", "1210")
    for ref, (x, y, code, mpn, value, nets, package) in extra.items():
        sheet["parts"].append(
            {
                "ref": ref,
                "x": x,
                "y": y,
                "rotation": 0 if ref in ("U4", "J1") else 270,
                "code": code,
                "mpn": mpn,
                "device": mpn,
            }
        )
        c["bom"].append(
            {
                "ref": ref,
                "package": package,
                "code": code,
                "mpn": mpn,
                "binding": digest([ref, code, mpn, value]),
            }
        )
        if value:
            sheet["changedValues"][ref] = value
        for number, net in enumerate(nets.split(), 1):
            pins[f"{ref}.{number}"] = net
    for item in sheet["parts"]:
        placement = {
            "R6": (60, 100),
            "C12": (140, 100),
            "C15": (220, 100),
            "C16": (300, 100),
            "C9": (385, 100),
            "C13": (825, 415),
            "C14": (905, 415),
        }.get(item["ref"])
        if placement:
            item.update(x=placement[0], y=placement[1])
    for ref in ("R3", "C4", "C6"):
        code, mpn, value = (
            (p["trimCode"], "0603WAF4021T5E", "4.02kΩ")
            if ref == "R3"
            else (p["eachCode"], *CAPS[p["eachPF"]])
        )
        next(r for r in sheet["parts"] if r["ref"] == ref).update(code=code, mpn=mpn, device=mpn)
        next(r for r in c["bom"] if r["ref"] == ref).update(
            code=code, mpn=mpn, binding=digest([ref, code, mpn, value])
        )
        sheet["changedValues"][ref] = value
    c["buckRecheck"]["parts"].update(
        {r["ref"]: r["code"] for r in c["bom"] if r["ref"] in {*extra, "R3", "C4", "C6"}}
    )
    base_values = {
        "C1": "22uF",
        "C3": "100nF",
        "L1": "47uH",
        "R1": "100kΩ",
        "R2": "14kΩ",
        "C7": "1uF",
        "C9": "4.7uF",
        "C10": "10uF",
        "C11": "10pF",
        "R4": "100kΩ",
        "R5": "11.5kΩ",
    }
    for item in c["bom"]:
        ref = item["ref"]
        if ref.startswith(("C", "R", "L")):
            if ref not in sheet["changedValues"]:
                sheet["changedValues"][ref] = base_values[ref]
            item["value"] = sheet["changedValues"][ref]
        else:
            item["value"] = item["mpn"]
        item["qty"] = 1
    c["netlist"] = {}
    c["noConnects"] = []
    for key, net in pins.items():
        if net == "NC":
            c["noConnects"].append(key)
        else:
            c["netlist"].setdefault(net, []).append(key)
    sheet["texts"] = [t for t in sheet["texts"] if t[1] not in (715, 160, 95, 65)]
    sheet["texts"] += [
        (40, 730, "INPUT / TPS259570"),
        (255, 735, "J1  RAW / GND   |   RC AUTO EN"),
        (620, 785, f"VOUT {bank['nominalUF']}uF   C4/C6 {p['eachPF']}pF EACH"),
        (60, 165, "SW2 RC 22R + 1nF"),
    ]
    for wire in sheet["wires"]:
        for i, (a, b) in enumerate(zip(wire["line"], wire["line"][1:])):
            if a[1] == b[1] and a[1] in (520, 670) and a[0] < 670 < b[0]:
                wire["line"].insert(i + 1, [670, a[1]])
                break
    sheet["wires"].append({"name": "BUCK_EN", "line": [[410, 530], [455, 530]]})
    return sheet


def extra_routes(sheet, points):
    for key, net in sheet["pins"].items():
        ref = key.split(".")[0]
        if net == "NC" or ref not in {*PARTS, "C15", "C16"}:
            continue
        x, y = points[key]
        if ref == "R10":
            yield {"name": net, "line": [[x, y], [x, 670 if key == "R10.1" else 520]]}
            continue
        cx, cy = PARTS.get(ref, (0, 100))[:2]
        if ref in ("U4", "J1"):
            end = [x + (-30 if x < cx else 30), y]
        else:
            end = [x, y + (25 if y > cy else -25)]
        yield {"name": net, "line": [[x, y], end]}


def bom_csv(sheet):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Ref", "LCSC", "MPN", "Package", "Value", "Qty", "Nets", "Status"])
    for part in sheet["calculation"]["candidates"][0]["bom"]:
        ref = part["ref"]
        nets = " ".join(
            k.split(".")[1] + "=" + v for k, v in sheet["pins"].items() if k.startswith(ref + ".")
        )
        writer.writerow(
            [
                ref,
                part["code"],
                part["mpn"],
                part["package"],
                part["value"],
                part["qty"],
                nets,
                "DRAFT_ONLY",
            ]
        )
    return out.getvalue()
