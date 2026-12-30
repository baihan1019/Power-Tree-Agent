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
    "R6": (695, 95),
    "C12": (795, 95),
    "C13": (915, 95),
    "C14": (1025, 95),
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


def tree(fields, topology, joint_group=None):
    if joint_group in ("protected", "ti_3300", "ti_2200", "ti_1500"):
        from .protected import protected

        return protected(fields, topology, None if joint_group == "protected" else int(joint_group[3:]))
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
    if joint_group is not None:
        from packages.circuit_ir.diagnostic import digest
        from packages.simulation.recipes import GROUPS, recheck

        if joint_group not in GROUPS:
            raise ValueError("JOINT_GROUP")
        sheet["request"]["joint_group"] = joint_group
        pf, uf = GROUPS[joint_group]
        sheet["texts"].append((560, 715, f"HYBRID STUDY   C4 / C6 {pf} pF EACH   C8 {uf} uF"))
        changes = {}
        if pf != 39:
            cap = (
                ("C1636", "0603CG102J500NT", "1nF")
                if pf == 1000
                else ("C2991172", "0603CG222J500NT", "2.2nF")
                if pf == 2200
                else ("C880279", "0603CG152J500NT", "1.5nF")
            )
            changes.update(C4=cap, C6=cap)
        if uf == "4.7":
            changes["C8"] = ("C19666", "CL10A475KO8NNNC", "4.7uF")
        if joint_group in ("damped", "buffered", "wide"):
            checked = recheck(req, candidate["id"] == "cascade")
            candidate["originalBoost"] = candidate["boost"]
            candidate["boost"] = checked["boostByUH"]["22"]
            candidate["dampedRecheck"] = checked
            buck = candidate["buckRecheck"]
            candidate["baselineBuck"] = buck
            candidate["buckRecheck"] = {
                "parts": dict(buck["parts"]),
                "staticEnvelope": checked["staticEnvelope"],
                "busCeilingA": buck["busCeilingA"],
                "status": "DRAFT",
            }
            cap = ("C190576", "0603CG332J500NT", "3.3nF")
            changes.update(
                C4=cap,
                C6=cap,
                L2=("C167883", "FNR4030S220MT", "22uH"),
                R3=("C23016", "0603WAF3741T5E", "3.74kΩ"),
            )
            for ref, code, mpn, value, nets in [
                ("R6", "C23345", "0603WAF220JT5E", "22Ω", ("boost_SW", "snubber")),
                ("C12", "C1636", "0603CG102J500NT", "1nF", ("snubber", "GND")),
            ]:
                x, y = POSITIONS[ref]
                sheet["parts"].append({"ref": ref, "x": x, "y": y, "rotation": 270})
                candidate["bom"].append({"ref": ref, "package": "0603"})
                changes[ref] = (code, mpn, value)
                for i, n in enumerate(nets, 1):
                    pin = f"{ref}.{i}"
                    pins[pin] = "SNUB" if n == "snubber" else ALIASES[n]
                    candidate["netlist"].setdefault(n, []).append(pin)
            sheet["texts"].append((405, 95, "SW2 RC   22R + 1nF"))
            if joint_group in ("buffered", "wide"):
                sheet["texts"].append(
                    (860, 160, "VOUT   188uF TOTAL" if joint_group == "wide" else "VOUT   88uF TOTAL")
                )
                template = next(row for row in candidate["bom"] if row["ref"] == "C2")
                if template["code"] != "C53084530":
                    raise ValueError("BANK_DRIFT")
                for ref in ("C13", "C14"):
                    x, y = POSITIONS[ref]
                    sheet["parts"].append({"ref": ref, "x": x, "y": y, "rotation": 270})
                    candidate["bom"].append({**template, "ref": ref})
                    changes[ref] = (template["code"], template["mpn"], "22uF")
                    for i, n in enumerate(("rail_5", "GND"), 1):
                        pin = f"{ref}.{i}"
                        pins[pin] = ALIASES[n]
                        candidate["netlist"][n].append(pin)
                    candidate["buckRecheck"]["parts"][ref] = template["code"]
                if joint_group == "wide":
                    for ref in ("C2", "C5", "C13", "C14"):
                        changes[ref] = ("C2932477", "CL32A476KOJNNNE", "47uF")
                        candidate["buckRecheck"]["parts"][ref] = "C2932477"
                        next(r for r in candidate["bom"] if r["ref"] == ref)["package"] = "1210"
        sheet["changedValues"] = {}
        for ref, (code, mpn, value) in changes.items():
            part = next(p for p in sheet["parts"] if p["ref"] == ref)
            part.update(code=code, mpn=mpn, device=mpn)
            row = next(p for p in candidate["bom"] if p["ref"] == ref)
            row.update(code=code, mpn=mpn, binding=digest([ref, code, mpn, value]))
            if ref == "R3":
                row["package"] = "0603"
            sheet["changedValues"][ref] = value
            if ref in ("C4", "C6", "R3"):
                candidate["buckRecheck"]["parts"][ref] = code
        if pf in (1500, 2200, 3300):
            for wire in sheet["wires"]:
                for pt in wire["line"]:
                    if pt[0] in (800, 900):
                        pt[1] = {655: 660, 625: 620}.get(pt[1], pt[1])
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
            part = next(item for item in sheet["parts"] if item["ref"] == ref)
            cx, cy = part["x"], part["y"]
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
    if "protection" in sheet:
        from .protected import extra_routes

        wires.extend(extra_routes(sheet, points))
    return wires
