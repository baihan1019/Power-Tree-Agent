"""Offline TB3–TB7 screening. SI Decimal computations; no production authority."""

import json
import re
from decimal import ROUND_FLOOR, localcontext
from decimal import Decimal as D
from pathlib import Path

from packages.circuit_ir.candidate import compile_tb2
from packages.circuit_ir.diagnostic import digest
from packages.engineering.buck import CTX

DEFAULT = {"minV": "9", "maxV": "16", "directMA": "800", "ldoMA": "120", "boostMA": "20"}
NUM = r"([0-9]{1,4}(?:[.][0-9]{1,4})?)"
PATTERN = (
    r"输入 *"
    + NUM
    + r" *[-~至～] *"
    + NUM
    + r" *V[,，] *5 *V *"
    + NUM
    + r" *mA[,，] *3[.]3 *V *"
    + NUM
    + r" *mA[,，] *12 *V *"
    + NUM
    + r" *mA"
)
HASH = "11566fc37ca8cf298195e2ae502e89002697218b50d37e03e15ab0bb9ca39ac1"


def fmt(n):
    return format(D(n).normalize(), "f")


def clean(fields):
    if not isinstance(fields, dict) or set(fields) != set(DEFAULT):
        raise ValueError("FIELDS")
    if any(not isinstance(x, str) or not re.fullmatch(NUM, x) or D(x) <= 0 for x in fields.values()):
        raise ValueError("NUMBER")
    if D(fields["minV"]) > D(fields["maxV"]):
        raise ValueError("INPUT_RANGE")
    return {k: fmt(fields[k]) for k in DEFAULT}


def parse(text):
    match = (
        re.fullmatch(PATTERN, text.strip(), re.ASCII)
        if isinstance(text, str) and len(text) <= 256
        else None
    )
    if not match:
        raise ValueError("REQUIREMENTS_FORMAT")
    return clean(dict(zip(DEFAULT, match.groups(), strict=True)))


def check_proposal(proposal, fields):
    if (
        not isinstance(proposal, dict)
        or set(proposal) != {"topology", "targetV"}
        or proposal["topology"] not in ("BUCK", "BOOST")
    ):
        raise ValueError("PROPOSAL_INVALID")
    if proposal["targetV"] not in ("5", "12", "3.3"):
        raise ValueError("TARGET")
    vo = D(proposal["targetV"])
    if proposal["topology"] == "BUCK" and D(fields["minV"]) <= vo:
        raise ValueError("BUCK_MIN_VIN")
    if proposal["topology"] == "BOOST" and D(fields["maxV"]) >= vo:
        raise ValueError("BOOST_MAX_VIN")


def validate(nodes, edges):
    incoming = {n: 0 for n in nodes}
    for a, b in edges:
        if a not in nodes or b not in nodes:
            raise ValueError("REFERENCE")
        incoming[b] += 1
    if incoming.get("source") != 0 or any(n != 1 for k, n in incoming.items() if k != "source"):
        raise ValueError("DRIVER_COUNT")
    order = ["source"]
    for node in order:
        order.extend(b for a, b in edges if a == node)
    if len(order) != len(nodes):
        raise ValueError("CYCLE")
    return order


def ldo(lo, hi, load, ambient):
    if not all(D(x).is_finite() for x in (lo, hi, load, ambient)) or not 0 < lo <= hi or load < 0:
        raise ValueError("LDO_DOMAIN")
    errors = []
    if lo < D("3.538"):
        errors.append("DROPOUT")
    if hi > D("5.5") or lo < D("1.45"):
        errors.append("LDO_VIN")
    if load > D(".5"):
        errors.append("LDO_CURRENT")
    loss = (hi - D("3.3")) * load
    iq = D(".000040")
    theta, tj_max = D("231.1"), D(125)
    temp = D(ambient) + (max(loss, D(0)) + hi * iq) * theta
    # Invert the same DBV screening equation; never round available current up.
    ceiling = None
    if "DROPOUT" not in errors and "LDO_VIN" not in errors:
        available = ((tj_max - D(ambient)) / theta - hi * iq) / (hi - D("3.3"))
        ceiling = min(D(".5"), max(D(0), available)).quantize(D(".000001"), rounding=ROUND_FLOOR)
    if temp > tj_max:
        errors.append("THERMAL")
    return {
        "inputA": fmt(load + iq),
        "loadLossW": fmt(loss),
        "junctionEstimateC": fmt(temp),
        "junctionMarginC": fmt(tj_max - temp),
        "currentCeilingA": fmt(ceiling) if ceiling is not None else None,
        "headroomV": fmt(lo - D("3.538")),
        "errors": errors,
        "thermalVerified": False,
        "device": "TLV75533PDBVR",
    }


def boost(lo, hi, vo, load):
    if not all(D(x).is_finite() for x in (lo, hi, vo, load)) or not 0 < lo <= hi < vo or load < 0:
        raise ValueError("BOOST_DOMAIN")
    errors = []
    if lo < D("1.8") or hi > 6 or vo > 28:
        errors.append("BOOST_VIN_OR_VOUT")
    # Screening assumptions, not guaranteed device parameters.
    current = vo * load / (lo * D(".80"))
    if current >= D(".350"):
        errors.append("CURRENT_LIMIT")
    inductance = D("0.000010")
    turn = inductance * D(".450") / lo
    if turn > D(".000004"):
        errors.append("ON_TIME")
    corners = []
    for v in sorted({lo, hi, max(lo, min(hi, vo / 2))}):
        fs = v * (vo - v) / (D(".350") * inductance * vo)
        # TI SLVS413L eqs. 2–4 evaluated at a conservative 350 mA threshold.
        ip = D(".350")
        requested = 2 * load * (vo - v + D(".3")) / (ip**2 * inductance)
        available = D(".80") * ip**2 * inductance * min(fs, D(1000000)) / (2 * (vo - v))
        if load > available:
            errors.append("PFM_LOAD")
        if requested > 1000000:
            errors.append("PFM_RATE")
        corners.append(
            {
                "vinV": fmt(v),
                "pfmBoundaryHz": fmt(fs),
                "estimatedPulseHz": fmt(requested),
                "estimatedMaxA": fmt(available),
            }
        )
        if fs > 1000000:
            errors.append("PFM_FREQUENCY")
    upper, bottom = D(100000), D(11500)
    feedback = D("1.233") * (1 + upper / bottom)
    return {
        "inputA": fmt(current),
        "mode": "PFM",
        "errors": sorted(set(errors)),
        "corners": corners,
        "diodeReverseMinV": fmt(vo),
        "diodePeakFloorA": "0.45",
        "turnOnUs": fmt(turn * 1000000),
        "nominalFeedbackV": fmt(feedback) if vo == 12 else None,
        "peakVerified": False,
        "device": "TPS61040DBVR",
    }


def affected(event):
    return {
        "load": ["electrical", "bom", "simulation", "layout", "approval"],
        "part": ["electrical", "bom", "simulation", "layout", "approval"],
        "price": ["quote"],
        "stock": ["quote", "procurement"],
        "move": ["layout", "approval"],
        "expiry": ["approval"],
    }[event]


def apply_result(current, submitted, result):
    return result if current == submitted else None


def branches(series):
    raw = json.loads(Path("examples/eda-m6.json").read_bytes())
    if digest(raw) != HASH:
        raise ValueError("CATALOG_DRIFT")
    lib = {r["id"]: r["list"][0] for r in raw["rows"] if len(r["list"]) == 1}
    data = compile_tb2()
    bom = [
        {
            "ref": k,
            "mpn": x["mpn"],
            "code": x["lcscId"],
            "package": x["package"],
            "binding": x["bindingHash"],
        }
        for k, x in data["identities"].items()
    ]
    netlist = {}

    def append(net, endpoint):
        netlist.setdefault(net, []).append(endpoint)

    mapping = {"VIN": "rail_in", "VOUT": "rail_5", "GND": "GND"}
    for net in data["ir"]["nets"]:
        for p in net["endpoints"]:
            append(
                mapping.get(net["name"], net["name"].replace("N_BUCK_", "buck_")),
                p["instanceId"][5:].upper() + "." + p["pin"],
            )
    feed = "rail_33" if series else "rail_5"
    parts = [
        ("U2", "C404027", ["rail_5", "GND", "rail_5", None, "rail_33"]),
        ("C7", "C15849", ["rail_5", "GND"]),
        ("C8", "C15849", ["rail_33", "GND"]),
        ("U3", "C7722", ["boost_SW", "GND", "boost_FB", feed, feed]),
        ("L2", "C167879", [feed, "boost_SW"]),
        ("D1", "C2480", ["rail_12", "boost_SW"]),
        ("C9", "C19666", [feed, "GND"]),
        ("C10", "C13585", ["rail_12", "GND"]),
        ("R4", "C19679999", ["rail_12", "boost_FB"]),
        ("R5", "C25949", ["boost_FB", "GND"]),
        ("C11", "C91367", ["rail_12", "boost_FB"]),
    ]
    for ref, code, names in parts:
        x = lib[code]
        if x["code"] != code or sorted(int(a[0]) for a in x["pins"]) != list(range(1, len(names) + 1)):
            raise ValueError("BINDING")
        bom.append(
            {"ref": ref, "code": code, "mpn": x["mpn"], "package": x["package"], "binding": digest(x)}
        )
        for i, n in enumerate(names, 1):
            if n:
                append(n, f"{ref}.{i}")
    return bom, netlist


def resize(lo, hi, bus):
    from datetime import UTC, datetime
    from decimal import ROUND_CEILING

    from packages.components.resolve import resolve
    from packages.components.review import review
    from packages.components.service import revised_inputs, run
    from packages.contracts import DesignInput
    from packages.engineering import inspect_buck

    if not D(".1") < bus <= 2 or not 5 < lo <= hi <= 28:
        return {"status": "OUT_OF_DOMAIN"}
    design = json.loads(Path("examples/tb2.json").read_bytes())
    voltage = design["requirements"]["source"]["voltage"]
    nominal = min(hi, max(lo, D(12)))
    for name, value in zip(("min", "nominal", "max"), (lo, nominal, hi)):
        voltage[name]["value"] = fmt(value)
    design["tree"]["nodes"][1]["target"]["value"] = fmt(nominal)
    load = design["requirements"]["loads"][0]
    current = fmt(bus.quantize(D(".000001"), rounding=ROUND_CEILING))
    load["continuous"]["value"] = load["step"]["high"]["value"] = current
    try:
        obj = DesignInput.model_validate(design)
        calc = inspect_buck(obj).model_dump()
    except ValueError:
        return {"status": "DESIGN_OUT_OF_DOMAIN"}
    result = {
        "busCeilingA": current,
        "choices": calc["choices"],
        "issues": [i["code"] for i in calc["issues"]],
    }
    try:
        try:
            data = run(obj, revised=True)[1]
        except ValueError as miss:
            if str(miss) != "NO_CANDIDATE_L":
                raise
            profile, plan, snap, rows, ref = revised_inputs()
            available = {
                fmt(p.nominal.number("H") * 1000000) for p in snap.products if p.category == "INDUCTOR"
            }
            plan["inductors_uH"] = [v for v in plan["inductors_uH"] if v in available]
            if not plan["inductors_uH"]:
                raise
            result["initialRejection"] = str(miss)
            data = resolve(obj, profile, plan, snap, rows, ref, datetime.now(UTC))
            data["audit"] = review(obj, snap, data)
        result["resolvedChoices"] = data["result"]["choices"]
        result["resolvedIssues"] = [i["code"] for i in data["bom"]["issues"]]
        result["electrical"] = data["bom"]["electrical"]
        result["parts"] = {i["refdes"]: i["part"]["lcscId"] for i in data["selection"]["items"]}
        result.update(
            status="DRAFT",
            selectionId=data["bom"]["selectionId"],
            staticEnvelope=[data["audit"]["lowV"], data["audit"]["highV"]],
        )
    except ValueError as e:
        result["status"] = str(e) if str(e).startswith("NO_CANDIDATE_") else "RECHECK_BLOCKED"
    return result


def solve(fields, lock="auto"):
    fields = clean(fields)
    if lock not in ("auto", "parallel", "cascade"):
        raise ValueError("LOCK")
    with localcontext(CTX):
        lo, hi, direct, linear, step = [D(fields[k]) for k in DEFAULT]
        direct, linear, step = direct / 1000, linear / 1000, step / 1000
        check_proposal({"topology": "BUCK", "targetV": "5"}, fields)
        candidates = []
        for key in ("parallel", "cascade"):
            if lock not in ("auto", key):
                continue
            cascade = key == "cascade"
            edges = [
                ("source", "buck"),
                ("buck", "ldo"),
                ("ldo" if cascade else "buck", "boost"),
                ("buck", "load_5"),
                ("ldo", "load_33"),
                ("boost", "load_12"),
            ]
            order = validate({"source", "buck", "ldo", "boost", "load_5", "load_33", "load_12"}, edges)
            # Propagate design envelopes, not measured outputs. Fixed screening efficiencies.
            floor, ceil = D("4.85"), D("5.15")
            iterations = []
            for _ in range(20):
                up = boost(*((D("3.135"), D("3.465")) if cascade else (floor, ceil)), D(12), step)
                reg = ldo(floor, ceil, linear + (D(up["inputA"]) if cascade else 0), 50)
                bus = direct + D(reg["inputA"]) + (0 if cascade else D(up["inputA"]))
                buck = resize(lo, hi, bus)
                iterations.append(
                    {"minV": fmt(floor), "maxV": fmt(ceil), "busA": fmt(bus), "status": buck["status"]}
                )
                if "staticEnvelope" not in buck:
                    break
                low, high = map(D, buck["staticEnvelope"])
                interval = min(low, floor), max(high, ceil)
                if interval == (floor, ceil):
                    break
                floor, ceil = interval
            else:
                raise ValueError("NO_CONVERGENCE")
            source = ceil * bus / (lo * D(".85"))
            errors = reg["errors"] + up["errors"]
            if bus * D("1.2") > 2:
                errors.append("BUCK_CURRENT")
            if source > 2:
                errors.append("SOURCE_CURRENT")
            # An upper tolerance limit is not a mandatory operating voltage.
            warnings = ["BUCK_HEADROOM_UNVERIFIED"] if lo <= ceil else []
            if hi > 28 or lo < D("4.5"):
                errors.append("BUCK_INPUT")
            if buck["status"] != "DRAFT":
                errors.append(buck["status"])
            if buck.get("electrical") == "FAIL":
                errors.append("BUCK_RECHECK_FAIL")
            bom, nets = branches(cascade)
            if "parts" in buck and buck["parts"] != {b["ref"]: b["code"] for b in bom[:11]}:
                errors.append("REFERENCE_GROUP_CHANGED")
            candidates.append(
                {
                    "id": key,
                    "order": order,
                    "iterations": iterations,
                    "edges": edges,
                    "busA": fmt(bus),
                    "sourceA": fmt(source),
                    "marginA": fmt(2 - bus * D("1.2")),
                    "ldo": reg,
                    "boost": up,
                    "bom": bom,
                    "netlist": nets,
                    "errors": errors,
                    "warnings": warnings,
                    "noConnects": ["U1.5", "U2.4"],
                    "nets": {"source": "rail_in", "boost": "rail_12"},
                    "buckRecheck": buck,
                    "referenceOnly": True,
                    "canWrite": False,
                    "verdict": "FAIL" if errors else "UNKNOWN",
                }
            )
        candidates.sort(key=lambda c: (len(c["errors"]), D(c["sourceA"])))
        return {
            "fields": fields,
            "lock": lock,
            "candidates": candidates,
            "revision": digest([fields, lock]),
            "assumptions": {
                "buckEfficiency": "0.85",
                "boostEfficiency": "0.80",
                "groundCurrentA": "0.000040",
                "busEnvelopeV": ["4.85", "5.15"],
                "sourceLimitA": "2",
                "ambientC": "50",
            },
            "unresolved": [
                "BUCK_RESIZE",
                "CAP_BIAS",
                "PFM_PEAK",
                "THERMAL_BOARD",
                "DYNAMIC_MODEL",
                "EDA_READBACK",
            ],
        }
