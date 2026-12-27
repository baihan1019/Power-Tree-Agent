"""Finite offline search. Diagnostic combinations do not confer purchasing rights."""

from decimal import Decimal as D
from decimal import localcontext
from itertools import product

from packages.adapters.lceda.bind import bind
from packages.adapters.lcsc.catalog import digest
from packages.components.procurement import procurement
from packages.engineering.buck import CTX, preview
from packages.engineering.math_buck import series
from packages.engineering.types import CalcRequest

ROLES = {
    "IC": "U1",
    "L": "L1",
    "Cin": "C1",
    "Cout": "C2",
    "Cboot": "C3",
    "Cff": "C4",
    "Rtop": "R1",
    "Rbottom": "R2",
}
TRIM_ROLES = {**ROLES, "Rtrim": "R3"}
CATEGORIES = {"L": "INDUCTOR", "IC": "IC", "C": "CAPACITOR", "R": "RESISTOR"}


def matches(role, p, target):
    if p.category != CATEGORIES.get(role, CATEGORIES.get(role[0])):
        return False
    if role == "IC":
        return (
            p.part.mpn == "TPS54202DDCR" and p.part.manufacturer == "TI" and p.part.package == "SOT-23-6"
        )
    if role in ("Cin", "Cout"):
        return p.nominal.number("F") >= target.theoretical.number("F")
    if role == "Cff":
        return abs(p.nominal.number("F") / target.theoretical.number("F") - 1) <= D("0.1")
    return target.nominal == p.nominal


def recheck(design, profile, plan, group, selection_id):
    roles = TRIM_ROLES if len(group) == len(TRIM_ROLES) else ROLES
    parts = dict(zip(roles, group, strict=True))
    p = dict(plan)
    induct = parts["L"]
    for k, unit in [("isat", "A"), ("ratedRms", "A"), ("dcr", "Ohm")]:
        value = induct.rating(k, unit)
        p[k] = str(value) if value is not None else None
    p.update(inductors_uH=[str(induct.nominal.number("H") * 10**6)], lTolerance=induct.tolerance)
    resistors = parts["Rtop"], parts["Rbottom"]
    for name, r in zip(("top", "bottom"), resistors, strict=True):
        p[name] = [r.nominal.number("Ohm")] * 2
    p["rTol"] = str(max(D(x.tolerance) for x in resistors))
    p["ppm"] = max(x.rating("tempco", "ppm/K") or D(plan["ppm"]) for x in resistors)
    ta = design.requirements.ambient
    drift = max(abs(t.number("degC") - 25) for t in (ta.min, ta.max)) if ta else D(0)
    p["armDelta"] = [
        D(x.tolerance) + drift * (x.rating("tempco", "ppm/K") or D(plan["ppm"])) * D("1e-6")
        for x in resistors
    ]
    delta_by_role = dict(zip(("Rtop", "Rbottom"), p["armDelta"], strict=True))
    if "Rtrim" in parts:
        trim = parts["Rtrim"]
        resistors = (*resistors, trim)
        first = parts["Rtop"].nominal.number("Ohm")
        extra = trim.nominal.number("Ohm")
        delta_by_role["Rtrim"] = D(trim.tolerance) + drift * trim.rating("tempco", "ppm/K") * D("1e-6")
        p["armDelta"][0] = (first * delta_by_role["Rtop"] + extra * delta_by_role["Rtrim"]) / (
            first + extra
        )
        p["top"] = plan["top"]
        p["seriesTop"] = (first, extra)
    caps = [parts[k] for k in ("Cin", "Cout")]
    parallel = 2 if "Rtrim" in parts else 1
    p["selectedBanks"] = [caps[0].nominal.value, str(caps[1].nominal.number("F") * parallel)]
    ratios = [x.rating("effectiveRatio", "1") for x in caps]
    if any(v is not None and not 0 < v <= 1 for v in ratios):
        raise ValueError("INVALID_DERATING")
    p["capRatios"] = ratios
    if all(t is not None for t in ratios):
        if not 0 < min(ratios) <= max(ratios) <= 1:
            raise ValueError("INVALID_DERATING")
        p["effectiveRatio"] = str(min(ratios))
    for k, x in zip(("esrIn", "esrOut"), caps, strict=True):
        v = x.rating("esr", "Ohm")
        if k == "esrOut" and v is not None:
            v /= parallel
        p[k] = str(v) if v is not None else None
    clean = design.model_copy(update={"locks": []})
    design_id = "design_" + digest(design.model_dump(by_alias=True))[:32]
    result = preview(clean, profile, p, design_id)
    for s in result.steps:
        if s.metric in ("copperLoss", "inputWithCopper"):
            s.evidenceIds.extend(
                [induct.datasheetId, *[v.evidenceId for v in induct.specs if v.key == "dcr"]]
            )
        if s.metric in ("fbError", "vNom", "vLow", "vHigh"):
            s.evidenceIds.extend(x.datasheetId for x in resistors)
        if s.metric in ("inputRipple", "outputRipple"):
            s.evidenceIds.extend(dict.fromkeys(x.datasheetId for x in caps))
    result.request = CalcRequest(
        **{**result.request.model_dump(), "mode": "RECHECK", "selectionId": selection_id}
    )
    for choice in result.choices:
        choice.itemIds = ["item_" + roles[choice.role].lower()]
        if choice.role == "Cff":
            choice.nominal = parts["Cff"].nominal.model_copy(
                update={"value": format(parts["Cff"].nominal.number("F") * parallel, "f")}
            )
        if parallel == 2 and choice.role in ("Cout", "Cff"):
            choice.itemIds.append("item_c5" if choice.role == "Cout" else "item_c6")
    for constraint in result.constraints:
        if constraint.role == "Cout" and parallel == 2:
            constraint.count = 2
            for criterion in constraint.criteria:
                if criterion.metric == "nominal":
                    criterion.lower = criterion.upper = parts["Cout"].nominal
                elif criterion.metric in ("effective", "ratedRms", "esr"):
                    criterion.metric = "bank_" + criterion.metric
    reasons = [i.code for i in result.issues]
    for choice in result.choices:
        if (
            choice.role in ("Cin", "Cout")
            and choice.effective is None
            and choice.nominal.number("F") * (1 - D(parts[choice.role].tolerance))
            <= choice.theoretical.number("F")
        ):
            reasons.append(choice.role + "_TOLERANCE_LIMIT")
        if choice.role == "Cff" and abs(
            choice.nominal.number("F") / choice.theoretical.number("F") - 1
        ) > D("0.1"):
            reasons.append("CFF_OUTSIDE_SEARCH")
    if not induct.rating("dcr", "Ohm"):
        reasons.append("DCR_UNKNOWN")
    for k, x in parts.items():
        if k.startswith("R"):
            if D(x.tolerance) > D(plan["rTol"]):
                reasons.append(k + "_TOLERANCE")
            if not x.rating("tempco", "ppm/K"):
                reasons.append(k + "_TCR_UNKNOWN")
            elif x.rating("tempco", "ppm/K") > D(plan["ppm"]):
                reasons.append(k + "_TCR")
        if k.startswith("C"):
            rating = x.rating("voltage", "V")
            required = {
                "Cin": design.requirements.source.voltage.max.number("V") + D(plan["inputRipple"]) / 2,
                "Cboot": D("5.5"),
            }.get(
                k,
                design.requirements.loads[0].voltage.number("V")
                * (1 + D(design.requirements.loads[0].tolerance)),
            )
            if not rating:
                reasons.append(k + "_VOLTAGE_UNKNOWN")
            elif rating <= required:
                reasons.append(k + "_VOLTAGE")
    stress = {}
    for k, r in zip(delta_by_role, resistors, strict=True):
        vref = next(D(s["max"]["value"]) for s in profile["specs"] if s["key"] == "vref")
        current = vref / (resistors[1].nominal.number("Ohm") * (1 - p["armDelta"][1]))
        voltage = current * r.nominal.number("Ohm") * (1 + delta_by_role[k]) if k != "Rbottom" else vref
        stress[k] = {"voltageV": str(voltage), "powerW": str(voltage * current)}
        for name, value, unit in [("voltage", voltage, "V"), ("power", current * voltage, "W")]:
            rating = r.rating(name, unit)
            if not rating:
                reasons.append(k + "_" + name + "_UNKNOWN")
            elif value > rating:
                reasons.append(k + "_" + name)
    reasons.extend(["MANUFACTURER_CURVES_REQUIRED", "PACKAGE_REVIEW_REQUIRED", "CFF_LOOP_UNKNOWN"])
    return result, reasons, stress


def resolve(design, profile, plan, snapshot, rows, reference, now):
    with localcontext(CTX):
        return _resolve(design, profile, plan, snapshot, rows, reference, now)


def _resolve(design, profile, plan, snapshot, rows, reference, now):
    initial = preview(
        design.model_copy(update={"locks": []}),
        profile,
        plan,
        "design_" + digest(design.model_dump(by_alias=True))[:32],
    )
    if not initial.choices:
        raise ValueError(initial.issues[0].code)
    sid = initial.request.stageIds[0]
    snapshot_id = "snap_" + digest(snapshot.model_dump())[:32]
    initial_id = "calc_" + digest(initial.model_dump())[:32]
    targets = {c.role: c for c in initial.choices}
    bindings = {p.id: bind(p, rows, reference) for p in snapshot.products}
    rejected = [{"lcscId": x["id"], "reason": "UNMATCHED"} for x in rows if not x["list"]]
    pools = {}
    eligible = TRIM_ROLES if plan.get("seriesTemplate") else ROLES
    if any(x.role not in eligible or x.nodeId != sid for x in design.locks):
        raise ValueError("LOCK_CONFLICT")
    for role in eligible:
        locks = [x for x in design.locks if x.role == role]
        candidates = []
        for part in sorted(snapshot.products, key=lambda x: x.id):
            k = part.part
            if k.lcscId in plan.get("pendingCatalogReview", []):
                if role in ("Cin", "Cout"):
                    rejected.append(
                        {
                            "role": role,
                            "lcscId": k.lcscId,
                            "reason": "TOLERANCE_NOT_IN_SERIES_TABLE",
                            "evidence": "ev_torch_cc",
                        }
                    )
                continue
            if role.startswith("R") and plan.get("seriesTemplate"):
                if part.category != "RESISTOR":
                    continue
                bounds = {"Rtop": plan["top"], "Rtrim": [100, 10000], "Rbottom": plan["bottom"]}[role]
                if part.nominal.number("Ohm") not in series(bounds):
                    continue
            elif not matches(role, part, targets.get(role)):
                continue
            if any(
                x.manufacturer != k.manufacturer or x.mpn != k.mpn or (x.lcscId and x.lcscId != k.lcscId)
                for x in locks
            ):
                rejected.append({"role": role, "lcscId": k.lcscId, "reason": "LOCK_CONFLICT"})
                continue
            state = bindings[part.id]["state"]
            if state != "VERIFIED" or (
                design.requirements.allowedPackages
                and k.package not in design.requirements.allowedPackages
            ):
                rejected.append(
                    {
                        "role": role,
                        "lcscId": k.lcscId,
                        "reason": state if state != "VERIFIED" else "PACKAGE",
                    }
                )
                continue
            candidates.append(part)
        if not candidates and (role != "Rtrim" or locks):
            raise ValueError("LOCK_CONFLICT" if locks else "NO_CANDIDATE_" + role)
        if len(candidates) > design.policy.maxCandidatesPerRole:
            raise ValueError("SEARCH_INCOMPLETE")
        pools[role] = candidates

    def combinations():
        # Keep the original diagnostic pairs, then search the new strict branch.
        if not any(lock.role == "Rtrim" for lock in design.locks):
            for group in product(*(pools[k] for k in ROLES)):
                if all(
                    matches(k, v, targets[k])
                    for k, v in zip(ROLES, group, strict=True)
                    if k.startswith("R")
                ):
                    yield ROLES, group
        if not plan.get("seriesTemplate"):
            return
        strict = {}
        for k, group in pools.items():
            strict[k] = [
                v
                for v in group
                if not k.startswith("R")
                or (
                    D(v.tolerance) <= D(plan["rTol"])
                    and v.rating("tempco", "ppm/K") is not None
                    and v.rating("tempco", "ppm/K") <= D(plan["ppm"])
                )
            ]
        for group in product(*(strict[k] for k in TRIM_ROLES)):
            d = dict(zip(TRIM_ROLES, group, strict=True))
            upper = sum(d[k].nominal.number("Ohm") for k in ("Rtop", "Rtrim"))
            bottom = d["Rbottom"].nominal.number("Ohm")
            if not plan["top"][0] <= upper <= plan["top"][1] or bottom >= upper:
                continue
            load = design.requirements.loads[0]
            target = load.voltage.number("V")
            ref = next(D(s["typ"]["value"]) for s in profile["specs"] if s["key"] == "vref")
            if abs(ref * (1 + upper / bottom) - target) > target * D(load.tolerance):
                rejected.append(
                    {
                        "reason": "NOMINAL_OUTSIDE_TARGET",
                        "lcscId": d["Rbottom"].part.lcscId,
                        "role": "Rbottom",
                    }
                )
                continue
            yield TRIM_ROLES, group

    best = None
    for idx, (roles, group) in enumerate(combinations()):
        if idx >= design.policy.maxCombinations:
            raise ValueError("SEARCH_INCOMPLETE")
        items = [
            {
                "id": "item_" + ref.lower(),
                "refdes": ref,
                "stageId": sid,
                "slot": 1,
                "role": k,
                "fit": "FIT",
                "productId": x.id,
                "part": x.part.model_dump(),
                "binding": bindings[x.id],
                "locked": any(lock.role == k for lock in design.locks),
            }
            for (k, ref), x in zip(roles.items(), group, strict=True)
        ]
        if "Rtrim" in roles:
            for role, ref in (("Cout", "C5"), ("Cff", "C6")):
                item = next(x for x in items if x["role"] == role)
                items.append({**item, "id": "item_" + ref.lower(), "refdes": ref, "slot": 2})
        selection = {
            "designId": initial.request.designId,
            "initialCalcId": initial_id,
            "snapshotId": snapshot_id,
            "items": items,
        }
        selection_id = "sel_" + digest(selection)[:32]
        result, reasons, stress = recheck(design, profile, plan, group, selection_id)
        err = next((s.result.number("1") for s in result.steps if s.metric == "fbError"), D("Infinity"))
        if "Rtrim" in roles:
            reasons.append("SERIES_TEMPLATE_REVIEW")
            if (
                design.requirements.loads[0].ripplePp
                and err.is_finite()
                and (
                    err
                    + design.requirements.loads[0].ripplePp.number("V")
                    / (2 * design.requirements.loads[0].voltage.number("V"))
                    > D(design.requirements.loads[0].tolerance)
                )
            ):
                reasons.append("RIPPLE_MARGIN_REVIEW")
        key = (
            result.verdict == "FAIL",
            any(x.endswith("_TOLERANCE_LIMIT") or x == "CFF_OUTSIDE_SEARCH" for x in reasons),
            err,
            len(group),
            tuple(p.id for p in group),
        )
        rejected.append(
            {
                "selectionId": selection_id,
                "codes": [x["part"]["lcscId"] for x in items],
                "feedback": {
                    k: x.part.lcscId for k, x in zip(roles, group, strict=True) if k.startswith("R")
                },
                "template": plan.get("seriesTemplate") if "Rtrim" in roles else profile["template"],
                "reasons": reasons,
                "stress": stress,
                "fbError": str(err) if err.is_finite() else None,
            }
        )
        if best is None or key < best[0]:
            best = key, selection, result, selection_id, reasons
    if not best:
        raise ValueError("LOCK_CONFLICT" if design.locks else "NO_CANDIDATE_FB")
    _, selection, result, selection_id, reasons = best
    rows_out = procurement(selection["items"], snapshot, design.requirements.boards, now)
    issues = [i.model_dump() for i in result.issues]
    stock_codes = sorted({"STOCK_" + r["stock"] for r in rows_out if r["stock"] != "IN_STOCK"})
    for code in reasons + stock_codes:
        if any(i["code"] == code for i in issues):
            continue
        issues.append(
            {
                "id": "bom_" + str(len(issues)),
                "code": code,
                "level": "ERROR",
                "verdict": "UNKNOWN",
                "gate": "BOM",
                "blocking": True,
                "nodeId": sid,
                "edgeId": None,
                "itemId": None,
                "instanceId": None,
                "cornerId": None,
                "path": "",
                "actual": None,
                "criterion": None,
                "message": code,
                "remedy": "核对原厂证据与授权数据",
                "evidenceIds": [],
                "repair": None,
            }
        )
    bom = {
        "selectionId": selection_id,
        "recheckCalcId": "calc_" + digest(result.model_dump())[:32],
        "status": "DRAFT",
        "electrical": result.verdict,
        "identity": "PASS",
        "edaMapping": "UNKNOWN",
        "offerSnapshotId": snapshot_id,
        "procurement": rows_out,
        "issues": issues,
    }
    return {
        "selection": selection,
        "initial": initial.model_dump(),
        "result": result.model_dump(),
        "bom": bom,
        "rejections": rejected,
        "bindings": bindings,
    }
