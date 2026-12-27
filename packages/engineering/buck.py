"""Single-stage screening. Never grants release or writes external state."""

from decimal import ROUND_HALF_EVEN, Context, localcontext
from decimal import Decimal as D
from itertools import product

from packages.contracts import DesignInput, Q

from .math_buck import cripple, crossover, cstep, feedback, feedforward, inductance, ripple
from .types import (
    Budget,
    CalcRequest,
    CalcStep,
    CalculationResult,
    Choice,
    Constraint,
    Corner,
    Criterion,
    Issue,
)

CTX = Context(prec=34, rounding=ROUND_HALF_EVEN)


def dec(x):
    return format(x, "f")


def q(x, unit):
    return Q(value=dec(x), unit=unit)


def preview(design: DesignInput, profile, plan, design_id="design_preview"):
    with localcontext(CTX):
        return _solve(design, profile, plan, design_id)


def _solve(design, profile, p, design_id):
    req = design.requirements
    source = req.source
    nodes = design.tree.nodes
    stages = [n for n in nodes if n.kind in ("BUCK", "LDO", "BOOST")]
    sid = stages[0].id if stages else None
    out = CalculationResult(
        request=CalcRequest(
            designId=design_id,
            stageIds=[n.id for n in stages],
            profileIds=sorted({n.profileId for n in stages if n.profileId}),
        )
    )
    seen = set()

    def issue(code, msg, fix, hard=False, gate="V2", path="", cid=None, actual=None, criterion=None):
        if hard:
            out.verdict = "FAIL"
        if code not in seen:
            seen.add(code)
            out.issues.append(
                Issue(
                    id=f"issue_{len(seen)}",
                    code=code,
                    verdict="FAIL" if hard else "UNKNOWN",
                    gate=gate,
                    nodeId=sid,
                    path=path,
                    cornerId=cid,
                    actual=actual,
                    criterion=criterion,
                    message=msg,
                    remedy=fix,
                )
            )
        return out

    if len(nodes) != 5 or len(stages) != 1 or stages[0].kind != "BUCK" or len(req.loads) != 1:
        return issue("UNSUPPORTED_TOPOLOGY", "仅支持单源单级单负载 Buck", "检查拓扑", True, "V1", "/tree")
    if not profile or stages[0].profileId != profile["id"] or profile["id"] != "ti_tps54202ddcr":
        return issue("PROFILE_MISSING", "档案不匹配", "选择 TPS54202DDCR")
    load = req.loads[0]
    byid = {n.id: n for n in nodes}
    dest = {e.origin.nodeId: byid[e.to.nodeId] for e in design.tree.edges}
    origin = next(n for n in nodes if n.kind == "SOURCE")
    if (
        dest[dest[origin.id].id].id != sid
        or origin.sourceId != source.id
        or dest[dest[sid].id].loadId != load.id
        or dest[sid].target != load.voltage
        or dest[origin.id].target != source.voltage.nominal
    ):
        return issue(
            "TOPOLOGY_RANGE", "母线与需求不一致", "检查目标电压、源和负载引用", True, "V1", "/tree"
        )
    if design.locks or req.constraints or req.missing or any(not t.confirmed for t in req.traces):
        return issue(
            "REQUIREMENT_MISSING",
            "存在未处理的约束、锁料或待确认输入",
            "先核对需求",
            False,
            "INPUT",
            "/requirements",
        )
    specs = {s["key"]: s for s in profile["specs"]}

    def spec(k, key="typ"):
        return D(specs[k][key]["value"])

    vs = [getattr(source.voltage, t).number("V") for t in ("min", "nominal", "max")]
    vo = load.voltage.number("V")
    full = load.continuous.number("A")
    loads = [("full", full), ("light", load.light.number("A") if load.light else D(0))]
    if load.peak:
        loads.append(("peak", load.peak.number("A")))
    if load.step:
        loads.extend([("step_low", load.step.low.number("A")), ("step_high", load.step.high.number("A"))])
    amps = max(i for _, i in loads)
    limit = spec("ioutLimit", "max")
    if (
        vs[0] < spec("vinOperating", "min")
        or vs[2] > spec("vinOperating", "max")
        or vs[0] <= vo
        or vo <= spec("vref", "max")
    ):
        return issue(
            "TOPOLOGY_RANGE",
            "输入跨越输出或工作范围越界",
            "核对 4.5–28 V 输入和降压条件",
            True,
            "V1",
            "/requirements/source/voltage",
        )
    if amps > limit or full * (1 + D(req.currentReserve or 0)) > limit:
        return issue(
            "INPUT_OVERLOAD",
            "超出 2 A 工作范围或连续电流余量不足",
            "检查负载及余量",
            True,
            path="/requirements/loads/0",
        )
    if min(vo, full) < D("0.000001") or (load.ripplePp and load.ripplePp.number("V") < D("1e-9")):
        return issue("RULE_OUT_OF_DOMAIN", "需求精度超出初筛域", "检查单位")
    temps = [req.ambient.min, req.ambient.max] if req.ambient else [None]
    if any(t and not -100 <= t.number("degC") <= 200 for t in temps):
        return issue("RULE_OUT_OF_DOMAIN", "环境温度超出模型范围", "检查温度")
    if req.ambient and req.ambient.max.number("degC") >= spec("tjLimit", "max"):
        return issue("THERMAL_LIMIT", "环境已达结温上限", "重新评估散热", True)
    drift = max(abs(t.number("degC") - 25) for t in temps) if req.ambient else D(0)
    tol = D(p["rTol"]) + drift * D(p["ppm"]) * D("1e-6")
    refs = [spec("vref", k) for k in ("min", "typ", "max")]
    best = min(feedback(vo, refs, tol, p), default=None)
    if not best:
        return issue("NO_FEASIBLE_PART", "分压范围无候选", "检查阻值和功率限制", True)
    (err, _, _, rt, rb), outputs = best
    if outputs[-1] >= vs[0]:
        return issue("TOPOLOGY_RANGE", "考虑反馈误差后压差不足", "复核最低输入", True, "V1")
    fmin, fmax = spec("fs", "min"), spec("fs", "max")
    # Quadratic Vo*(1-Vo/Vin) peaks at Vin/2, including interior extrema.
    worst_v = min(outputs[2], max(outputs[0], vs[-1] / 2))
    lmin = inductance(vs[-1], worst_v, amps, fmin, D(p["kind"]))
    lt = D(p["lTolerance"])
    L = next((D(x) * D("1e-6") for x in p["inductors_uH"] if D(x) * D("1e-6") * (1 - lt) >= lmin), None)
    if L is None:
        return issue("NO_FEASIBLE_PART", "候选库中无满足纹波系数的电感", "扩充候选或复核工作模式", True)
    le = L * (1 - lt)
    di = ripple(vs[-1], worst_v, le, fmin)
    ripple_limit = load.ripplePp.number("V") if load.ripplePp else None
    step = load.step
    if step and not D("1e-9") <= D(step.maxDeviation) < 1:
        return issue("RULE_OUT_OF_DOMAIN", "阶跃偏差目标超出模型范围", "检查阶跃要求")
    esr = D(p["esrOut"] or 0)
    esri = D(p["esrIn"] or 0)
    dv = D(p["inputRipple"]) - amps * esri
    jump = step.high.number("A") - step.low.number("A") if step else D(0)
    excursion = vo * D(step.maxDeviation) - jump * esr if step else None
    if dv <= 0 or (ripple_limit and ripple_limit <= di * esr) or (step and excursion <= 0):
        return issue("ESR_LIMIT", "ESR 已耗尽纹波或瞬态预算", "选择更低 ESR", True)
    cin_min = max(amps / (4 * fmin * dv), spec("cinEffective", "min"))
    cs = cstep(jump, fmin, excursion) if step else None
    cr = cripple(di, fmin, ripple_limit - di * esr) if ripple_limit else None
    cf = crossover(outputs[0], spec("crossover", "max"))
    cout_min = max(cs or 0, cr or 0, cf)
    ratio = D(p["effectiveRatio"]) if p["effectiveRatio"] else None

    def bank(bound):
        return next(
            (D(x) * D("1e-6") for x in p["banks_uF"] if D(x) * D("1e-6") * (ratio or 1) > bound), None
        )

    cin, cout = bank(cin_min), bank(cout_min)
    if "selectedBanks" in p:
        cin, cout = map(D, p["selectedBanks"])
    if not cin or not cout:
        return issue("NO_FEASIBLE_PART", "电容组候选不足", "扩大并联组合或复核纹波", True)
    ri, ro = p.get("capRatios", (ratio, ratio))
    ce = cout * (ro or 1)
    ci = cin * (ri or 1)
    if "selectedBanks" in p and (ci <= cin_min or ce <= cout_min):
        issue("CAPACITY_LIMIT", "有效电容小于设计下限", "提高降额后有效容量", True)
    out.iterations = 1
    # Source current is only a lossless lower bound, so convergence stays false.
    issue("PROFILE_UNREVIEWED", "预览档案待独立审核，禁止放行", "核对手册、模板与测试基准")
    issue(
        "EVIDENCE_MISSING",
        "缺少效率、热板、偏流、关断时间、启动与环路证据",
        "补充曲线和动态验证，勿用理想电流选源",
    )
    if ratio is None:
        issue("EFFECTIVE_CAP_UNKNOWN", "电容未计偏压、温度及老化", "补充有效容值曲线")
    if not all([p["esrIn"], p["esrOut"], p["dcr"], p["isat"], p["ratedRms"]]):
        issue("PART_DATA_UNKNOWN", "ESR、DCR 或电感额定缺失", "补充实物数据，当前为理想估计")
    if not (
        ripple_limit
        and step
        and req.ambient
        and source.continuousLimit
        and req.currentReserve is not None
        and load.light
    ):
        issue(
            "REQUIREMENT_MISSING",
            "部分边界未指定，未声明轻载时附加零载探测",
            "补充纹波、轻载、阶跃、温度及源能力和余量",
            gate="INPUT",
            path="/requirements",
        )

    def record(metric, x, u, rule, op=None, bound=None, code=None, unknown=False):
        test = None
        state = "UNKNOWN" if unknown or x is None else "PASS"
        margin = None
        if op and bound is not None:
            lower = op in ("GE", "GT")
            test = Criterion(
                metric=metric,
                op=op,
                lower=q(bound, u) if lower else None,
                upper=None if lower else q(bound, u),
            )
            if x is not None:
                diff = x - bound if lower else bound - x
                if bound:
                    margin = dec(diff / abs(bound))
                if diff < 0 or (not diff and op in ("LT", "GT")):
                    state = "FAIL" if not unknown else "WARN"
                    issue(
                        code or "RULE_OUT_OF_DOMAIN",
                        f"{metric} 超出初筛边界",
                        "查看角点及依据，调整器件或工作条件",
                        not unknown,
                        cid=c.id,
                        actual=q(x, u),
                        criterion=test,
                    )
        s = CalcStep(
            id=f"s_{len(out.steps)}",
            stageId=sid,
            cornerId=c.id,
            ruleId=rule,
            metric=metric,
            inputs={"vin": c.vin, "iout": c.iout, **c.overrides},
            result=q(x, u) if x is not None else None,
            criterion=test,
            margin=margin,
            status=state,
        )
        out.steps.append(s)
        return s.id

    for vi, (tag, i), ti in product(range(3), loads, range(len(temps))):
        vin = vs[vi]
        # Extremes of ripple and inverse valley. Timing uses high f separately.
        for k, v in enumerate(dict.fromkeys([*outputs, min(outputs[2], max(outputs[0], vin / 2))])):
            for side, (hz, ind) in enumerate([(fmin, le), (fmax, L * (1 + lt))]):
                c = Corner(
                    id=f"c_{vi}_{tag}_{ti}_{k}_{side}",
                    stageId=sid,
                    vin=q(vin, "V"),
                    iout=q(i, "A"),
                    ambient=temps[ti],
                    overrides={"vo": q(v, "V"), "fs": q(hz, "Hz"), "L": q(ind, "H")},
                )
                out.corners.append(c)
                out.budgets.append(
                    Budget(
                        nodeId=sid,
                        cornerId=c.id,
                        directLoad=c.iout,
                        totalOutput=c.iout,
                        reserve=dec((limit - i) / i) if i else None,
                    )
                )
                source_limit = source.continuousLimit
                duration = (
                    load.peakDuration if tag == "peak" else step.hold if tag == "step_high" else None
                )
                if (
                    duration
                    and source.peakLimit
                    and duration.number("s") <= source.peakDuration.number("s")
                ):
                    source_limit = source.peakLimit
                record(
                    "idealInput",
                    v * i / vin,
                    "A",
                    "power_balance",
                    "LE",
                    source_limit.number("A") if source_limit else None,
                    "INPUT_OVERLOAD",
                )
                delta = ripple(vin, v, ind, hz)
                if i <= delta / 2 or i <= spec("skip"):
                    issue(
                        "RULE_OUT_OF_DOMAIN",
                        "轻载可能跳脉冲，CCM 结果不可用",
                        "需要轻载模型或实测",
                        cid=c.id,
                    )
                    record("ccmRipple", None, "A", "buck_ccm")
                    continue
                duty = v / vin
                record("duty", duty, "1", "buck_ccm")
                record("ton", duty / hz, "s", "ti_timing", "GE", spec("tonMin"), "TON_TYPICAL", True)
                record("toff", (1 - duty) / hz, "s", "ti_timing", unknown=True)
                record("ccmRipple", delta, "A", "buck_ccm")
                peak = i + delta / 2
                rms = (i * i + delta**2 / 12).sqrt()
                record(
                    "iPeak", peak, "A", "tps54202_eq10", "LT", spec("switchLimit", "min"), "SWITCH_LIMIT"
                )
                record(
                    "iValley",
                    i - delta / 2,
                    "A",
                    "ti_valley",
                    "LT",
                    spec("valleyLimit", "min"),
                    "SWITCH_LIMIT",
                )
                record(
                    "iRms",
                    rms,
                    "A",
                    "tps54202_eq9",
                    "LE",
                    D(p["ratedRms"]) if p["ratedRms"] else None,
                    "INDUCTOR_RMS",
                    not p["ratedRms"],
                )
                record(
                    "inputRipple",
                    i / (4 * hz * ci) + i * esri,
                    "V",
                    "tps54202_eq4",
                    "LE",
                    D(p["inputRipple"]),
                    unknown=not ri or not p["esrIn"],
                )
                record(
                    "outputRipple",
                    delta * (1 / (8 * hz * ce) + esr),
                    "V",
                    "tps54202_eq12",
                    "LE",
                    ripple_limit,
                    unknown=not ro or not p["esrOut"] or not ripple_limit,
                )
                record("capRms", delta / D(12).sqrt(), "A", "tps54202_eq15")
                if p["dcr"]:
                    loss = rms**2 * D(p["dcr"])
                    record("copperLoss", loss, "W", "copper", unknown=True)
                    record("inputWithCopper", (i * v + loss) / vin, "A", "power_balance", unknown=True)
    c = next(
        x
        for x in out.corners
        if x.vin == source.voltage.max and x.overrides["vo"] == q(worst_v, "V") and x.iout == q(amps, "A")
    )
    lc_corner = c
    worst_fb = max(outputs, key=lambda x: abs(x - vo))
    c = next(
        x
        for x in out.corners
        if x.vin == source.voltage.nominal
        and x.overrides["vo"] == q(worst_fb, "V")
        and x.iout == load.continuous
    )
    c.overrides.update(
        {"rt": q(rt, "Ohm"), "rb": q(rb, "Ohm"), "rTolerance": q(tol, "1"), "target": load.voltage}
    )

    def choice(role, bound, nom, effective, unit, series, ids):
        def val(x):
            return q(x, unit) if x is not None else None

        out.choices.append(
            Choice(
                stageId=sid,
                role=role,
                theoretical=val(bound),
                nominal=val(nom),
                effective=val(effective),
                series=series,
                stepIds=ids,
            )
        )
        if nom is not None:
            out.constraints.append(
                Constraint(
                    stageId=sid,
                    role=role,
                    allowedPackages=req.allowedPackages,
                    criteria=[Criterion(metric="nominal", op="EQ", lower=val(nom), upper=val(nom))],
                )
            )

    fb = [
        record("fbError", err, "1", "tps54202_eq7", "LE", D(load.tolerance), "FB_TOLERANCE"),
        record("vNom", outputs[1], "V", "tps54202_eq7"),
        record("vLow", outputs[0], "V", "tps54202_eq7"),
        record("vHigh", outputs[2], "V", "tps54202_eq7"),
    ]
    if "seriesTop" in p:
        main, trim = p["seriesTop"]
        choice("Rtop", None, main, None, "Ohm", "E96", fb)
        choice("Rtrim", None, trim, None, "Ohm", "E96", fb)
        for s in out.steps:
            if s.id in fb:
                s.inputs.update(
                    {
                        "R1": q(main, "Ohm"),
                        "R3": q(trim, "Ohm"),
                        "upperDelta": q(p["armDelta"][0], "1"),
                        "lowerDelta": q(p["armDelta"][1], "1"),
                    }
                )
    else:
        choice("Rtop", None, rt, None, "Ohm", "E96", fb)
    choice(
        "Rbottom",
        rt * refs[1] / (vo - refs[1]),
        rb,
        None,
        "Ohm",
        "E96",
        fb + [record("rIdeal", rt * refs[1] / (vo - refs[1]), "Ohm", "tps54202_eq6")],
    )
    c = lc_corner
    c.overrides.update(
        {
            "kind": q(D(p["kind"]), "1"),
            "lTolerance": q(lt, "1"),
            "cin": q(ci, "F"),
            "cout": q(ce, "F"),
            "vMin": q(outputs[0], "V"),
            "rt": q(rt, "Ohm"),
        }
    )
    if step:
        c.overrides.update({"deltaI": q(jump, "A"), "deviation": q(excursion, "V")})
    if ripple_limit:
        c.overrides["rippleLimit"] = load.ripplePp
    lsteps = [
        record("lMin", lmin, "H", "tps54202_eq8"),
        record(
            "stressFloor",
            spec("switchLimit", "max"),
            "A",
            "ti_stress",
            "LT",
            D(p["isat"]) if p["isat"] else None,
            "INDUCTOR_SATURATION",
            not p["isat"],
        ),
    ]
    choice("L", lmin, L, le, "H", "preferred", lsteps)
    choice(
        "Cin",
        cin_min,
        cin,
        ci if ri else None,
        "F",
        "bank",
        [record("cinMin", cin_min, "F", "tps54202_eq4"), record("cinRms", amps / 2, "A", "tps54202_eq5")],
    )
    fo = crossover(outputs[0], ce)
    capsteps = [
        record("cStep", cs, "F", "tps54202_eq11"),
        record("cRipple", cr, "F", "tps54202_eq12"),
        record("esrMax", ripple_limit / di if ripple_limit else None, "Ohm", "tps54202_eq13"),
        record("fo", fo, "Hz", "tps54202_eq14", "LT", spec("crossover", "max"), unknown=not ro),
    ]
    choice("Cout", cout_min, cout, ce if ro else None, "F", "bank", capsteps)
    ff = feedforward(fo, rt)
    choice(
        "Cff", ff, None, None, "F", None, [record("cffEstimate", ff, "F", "tps54202_eq16", unknown=True)]
    )
    boot = spec("boot")
    choice("Cboot", boot, boot, None, "F", "ceramic", [record("bootstrap", boot, "F", "ti_boot")])
    for constraint in out.constraints:

        def require(metric, op, amount, unit, constraint=constraint):
            bound = q(amount, unit)
            constraint.criteria.append(
                Criterion(
                    metric=metric,
                    op=op,
                    lower=bound if op in ("GT", "GE") else None,
                    upper=bound if op in ("LT", "LE") else None,
                )
            )

        match constraint.role:
            case "L":
                require("effective", "GE", lmin, "H")
                require("isatFloor", "GT", spec("switchLimit", "max"), "A")
                require("ratedRms", "GE", (amps**2 + di**2 / 12).sqrt(), "A")
            case "Cin":
                require("effective", "GT", cin_min, "F")
                require("voltageRating", "GT", vs[-1] + D(p["inputRipple"]) / 2, "V")
                require("ratedRms", "GE", amps / 2, "A")
            case "Cout":
                require("effective", "GT", cout_min, "F")
                require("ratedRms", "GE", di / D(12).sqrt(), "A")
                if ripple_limit:
                    require("esr", "LT", ripple_limit / di, "Ohm")
            case "Rtop" | "Rbottom" | "Rtrim":
                require("tolerance", "LE", D(p["rTol"]), "1")
                require("tempco", "LE", D(p["ppm"]), "ppm/K")
    return out
