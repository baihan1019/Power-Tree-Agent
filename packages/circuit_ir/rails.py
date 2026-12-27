"""Native three-rail draft. Retain M6 verdicts and use its verified bindings."""

from decimal import Decimal as D

from packages.planner.tree import solve

from .tb2_sheet import build

POSITIONS = {
    "C7": (60, 245),
    "U2": (190, 245),
    "C8": (320, 245),
    "C9": (320, 95),
    "L2": (420, 245),
    "U3": (550, 245),
    "D1": (695, 245),
    "C10": (795, 245),
    "R4": (895, 245),
    "R5": (995, 245),
    "C11": (1095, 245),
}
ALIASES = {
    "rail_in": "VIN",
    "rail_5": "VOUT",
    "rail_33": "V33",
    "rail_12": "V12",
    "GND": "GND",
    "buck_SW": "N_BUCK_SW",
    "buck_BOOT": "N_BUCK_BOOT",
    "buck_FB": "N_BUCK_FB",
    "buck_FB_MID": "N_BUCK_FB_MID",
    "boost_SW": "SW2",
    "boost_FB": "FB2",
}


def tree(fields, topology):
    data = solve(fields, topology)
    candidate = data["candidates"][0]
    if candidate["errors"] or candidate["warnings"]:
        raise ValueError("TREE_BLOCKED " + str(candidate["errors"] + candidate["warnings"]))
    req = data["fields"]
    if D(req["minV"]) < 9 or D(req["maxV"]) > 16:
        raise ValueError("BUCK_TEMPLATE_RANGE")
    sheet = build()
    for part in sheet["parts"]:
        part["y"] += 100
    for wire in sheet["wires"]:
        for point in wire["line"]:
            point[1] += 100
    pins = {p: ALIASES[n] for n, points in candidate["netlist"].items() for p in points}
    pins.update(dict.fromkeys(candidate["noConnects"], "NC"))
    if any(pins[p] != n for p, n in sheet["pins"].items()):
        raise ValueError("BUCK_PIN_DRIFT")
    for item in candidate["bom"]:
        ref = item["ref"]
        if ref not in POSITIONS:
            continue
        x, y = POSITIONS[ref]
        sheet["parts"].append(
            {
                "ref": ref,
                "x": x,
                "y": y,
                "rotation": 0 if ref.startswith("U") else (90 if ref == "R5" else 270),
                "code": item["code"],
                "mpn": item["mpn"],
                "device": item["mpn"] if ref != "D1" else "SS14_C2480",
            }
        )
    sheet.update(
        kind="TREE_DRAFT",
        pins=pins,
        calculation=data,
        request={
            "min_v": req["minV"],
            "max_v": req["maxV"],
            "load_ma": req["directMA"],
            "ldo_ma": req["ldoMA"],
            "boost_ma": req["boostMA"],
            "topology": topology,
        },
    )
    sheet["texts"] = [
        (
            65,
            785,
            f"POWER TREE   /   {candidate['id'].upper()}   /   {req['minV']} - {req['maxV']} V   |   5 V  {req['directMA']} mA   |   BUCK TOTAL  {candidate['buckRecheck']['busCeilingA']} A   |   DRAFT ONLY",
        ),
        (50, 310, f"02    LDO    /    3.3 V   {req['ldoMA']} mA"),
        (410, 310, f"03    BOOST    /    12 V   {req['boostMA']} mA"),
        (55, 95, "NOT FOR PRODUCTION"),
        (55, 65, "VOUT = 5 V   /   V33 = 3.3 V   /   V12 = 12 V"),
    ]
    return sheet


def routes(sheet, points):
    wires = list(sheet["wires"])
    if sheet["kind"] == "TREE_DRAFT":
        routed = set()

        def join(keys, via):
            a, b = keys.split()
            net = sheet["pins"][a]
            if sheet["pins"][b] != net:
                raise ValueError("ROUTE_NET")
            routed.update((a, b))
            wires.append({"name": net, "line": [list(points[a]), *via, list(points[b])]})

        join("U2.1 C7.1", [[100, 255], [100, 285], [60, 285]])
        join("U2.5 C8.1", [[280, 255], [280, 285], [320, 285]])
        wires.append({"name": "GND", "line": [[155, 245], [85, 245], [85, 195]]})
        routed.add("U2.2")
        join("C7.2 C8.2", [[60, 195], [85, 195], [320, 195]])
        join("D1.1 C11.1", [[695, 290], [795, 290], [895, 290], [1095, 290]])
        join("R4.2 C11.2", [[895, 195], [995, 195], [1095, 195]])
        for key, net in sheet["pins"].items():
            ref = key.split(".")[0]
            if ref not in POSITIONS or net == "NC" or key in routed:
                continue
            cx, cy = POSITIONS[ref]
            x, y = points[key]
            if ref.startswith("U"):
                if x == cx:
                    raise ValueError("PIN_AXIS")
                end = [x + (-50 if x < cx else 50), y]
            else:
                if y == cy:
                    raise ValueError("PIN_AXIS")
                end = [x, {"C10.1": 290, "R4.1": 290, "R5.1": 195}.get(key, y + (-35 if y < cy else 35))]
            if key == "R5.2":
                end = [1035, y]
            if any(t % 5 for t in end):
                raise ValueError("OFF_GRID")
            wires.append({"name": net, "line": [[x, y], end]})
    return wires
