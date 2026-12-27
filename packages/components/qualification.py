"""Physical review of a frozen selection. No procurement or EDA capabilities."""

import csv
import io
import re
from decimal import Decimal as D
from decimal import localcontext
from hashlib import sha256
from itertools import product

from packages.adapters.lcsc.catalog import digest
from packages.engineering.buck import CTX
from packages.engineering.math_buck import cripple, crossover, cstep, inductance, ripple

KEYS = ("selection", "case", "vin_V", "ambient_C", "load_A", "mode")
STEADY = ("vavg_V", "vmin_V", "vmax_V", "iin_A", "tj_C")
BANK = ("cin_uF", "cin_esr_mOhm", "cout_uF", "cout_esr_mOhm", "inductor_uH")
STEP = ("step_min_V", "step_max_V", "recovery_us")
FIELDS = (*STEADY, *BANK, *STEP)
HEAD = (*KEYS, *FIELDS, "source_sha256")
LABELS = {"full": "满载", "light": "轻载", "peak": "峰值", "step_up": "阶跃上升", "step_down": "阶跃下降"}


def fmt(x):
    return format(x, "f")


def template(design, selection):
    req = design.requirements
    load = req.loads[0]
    if not req.ambient:
        return []
    vs = req.source.voltage
    modes = {"full": load.continuous}
    if load.light:
        modes["light"] = load.light
    if load.peak:
        modes["peak"] = load.peak
    if load.step:
        modes.update(step_up=load.step.high, step_down=load.step.low)
    points = []
    for v, a, mode in product(
        dict.fromkeys(t.value for t in (vs.min, vs.nominal, vs.max)),
        dict.fromkeys(t.value for t in (req.ambient.min, req.ambient.nominal, req.ambient.max)),
        modes,
    ):
        points.append([selection, f"point_{len(points) + 1:02d}", v, a, modes[mode].value, mode])
    return points


def csv_template(points):
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(HEAD)
    for row in points:
        w.writerow([*row, *([""] * (len(HEAD) - len(KEYS)))])
    return "\ufeff" + buf.getvalue()


def parse(text, points):
    if not text:
        return {}
    if len(text.encode("utf8")) > 131072:
        raise ValueError("EVIDENCE_TOO_LARGE")
    rows = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    valid = {x[1]: x for x in points}
    parsed = {}
    try:
        if next(rows, None) != list(HEAD):
            raise ValueError("CSV_HEADER")
        for row in rows:
            if not row:
                continue
            if len(row) != len(HEAD) or row[: len(KEYS)] != valid.get(row[1]):
                raise ValueError("CASE_OR_SELECTION_MISMATCH")
            cid = row[1]
            if cid in parsed:
                raise ValueError("DUPLICATE_CASE")
            record = dict(zip(HEAD, row, strict=True))
            supplied = {k: record[k].strip() for k in FIELDS if record[k].strip()}
            if supplied and not re.fullmatch("[0-9a-f]{64}", row[-1]):
                raise ValueError("SOURCE_HASH_REQUIRED " + cid)
            if not supplied and row[-1]:
                raise ValueError("EMPTY_EVIDENCE " + cid)
            applicable = STEP if row[5].startswith("step") else (*STEADY, *BANK)
            if set(supplied) - set(applicable):
                raise ValueError("UNEXPECTED_METRIC " + cid)
            for name, v in supplied.items():
                if not re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,12})?", v):
                    raise ValueError("INVALID_NUMBER " + cid + " " + name)
                if (name in BANK and D(v) <= 0) or (name in ("iin_A", "recovery_us") and D(v) < 0):
                    raise ValueError("OUT_OF_RANGE " + cid + " " + name)
            parsed[cid] = ({k: D(v) for k, v in supplied.items()}, row[-1])
    except csv.Error as exc:
        raise ValueError("CSV_INVALID") from exc
    return parsed


def benchmark(design, data, profile, plan, text=""):
    with localcontext(CTX):
        return _benchmark(design, data, profile, plan, text)


def _benchmark(design, data, profile, plan, text):
    selection = data["bom"]["selectionId"]
    points = template(design, selection)
    measured = parse(text, points)
    load = design.requirements.loads[0]
    source = design.requirements.source
    audit = data["audit"]
    specs = {s["key"]: s for s in profile["specs"]}

    def spec(k, bound):
        return D(specs[k][bound]["value"])

    fs = spec("fs", "min")
    vo = load.voltage.number("V")
    window = vo * D(load.tolerance)
    max_i = max(
        q.number("A") for q in (load.continuous, load.peak, load.step.high if load.step else None) if q
    )
    step = load.step
    step_i = step.high.number("A") - step.low.number("A") if step else None
    allowed = load.ripplePp.number("V") if load.ripplePp else None
    rows = []
    for point in points:
        _, cid, vs, ta, amps, mode = point
        vin, ambient, current = map(D, (vs, ta, amps))
        m, raw_hash = measured.get(cid, ({}, ""))
        failures = []
        missing = []
        metrics = (
            {"maxLossEstimate_W": fmt((spec("tjLimit", "max") - ambient) / spec("thetaJA", "typ"))}
            if mode == "full"
            else {}
        )

        def check(label, ok, failures=failures):
            if not ok:
                failures.append(label)

        def need(names, missing=missing, m=m):
            missing.extend(n for n in names if n not in m)

        if mode.startswith("step"):
            need(STEP)
            if "step_min_V" in m:
                check("STEP_LOW", m["step_min_V"] >= vo * (1 - D(step.maxDeviation)))
            if "step_max_V" in m:
                check("STEP_HIGH", m["step_max_V"] <= vo * (1 + D(step.maxDeviation)))
            if "step_min_V" in m and "step_max_V" in m:
                check("STEP_ORDER", m["step_min_V"] <= m["step_max_V"])
            if "recovery_us" in m:
                check("RECOVERY", m["recovery_us"] * D("1e-6") <= step.recovery.number("s"))
        else:
            need(STEADY)
            for k in ("vavg_V", "vmin_V", "vmax_V"):
                if k in m:
                    check(k + "_WINDOW", abs(m[k] - vo) <= window)
            if "vmin_V" in m and "vmax_V" in m:
                pp = m["vmax_V"] - m["vmin_V"]
                check("V_ORDER", pp >= 0)
                if "vavg_V" in m:
                    check("MEAN_ORDER", m["vmin_V"] <= m["vavg_V"] <= m["vmax_V"])
                if allowed:
                    check("RIPPLE", pp <= allowed)
                else:
                    missing.append("ripple_target")
                metrics["ripple_mV"] = fmt(pp * 1000)
            if "tj_C" in m:
                metrics["temperatureRise_C"] = fmt(m["tj_C"] - ambient)
                if m["tj_C"] < ambient:
                    missing.append("thermal_reference_check")
                check("TJ", spec("tjLimit", "min") <= m["tj_C"] <= spec("tjLimit", "max"))
            if "iin_A" in m:
                limit = source.continuousLimit
                if (
                    mode == "peak"
                    and source.peakLimit
                    and load.peakDuration.number("s") <= source.peakDuration.number("s")
                ):
                    limit = source.peakLimit
                if limit:
                    check("SOURCE", m["iin_A"] <= limit.number("A"))
                else:
                    missing.append("source_limit")
                if "vavg_V" in m:
                    pin = vin * m["iin_A"]
                    pout = current * m["vavg_V"]
                    check("POWER_BALANCE", pin > 0 and 0 <= pout <= pin)
                    if pin > 0 and 0 <= pout <= pin:
                        metrics.update(
                            loss_W=fmt(pin - pout), efficiency=fmt(pout / pin) if current else None
                        )
            if mode == "full" or mode == "peak":
                need(BANK)
                if current <= spec("skip", "typ"):
                    missing.append("ccm_not_established")
                elif audit:
                    low, high = D(audit["lowV"]), D(audit["highV"])
                    v = max(low, min(high, vin / 2))
                    lmin = inductance(vin, v, max_i, fs, D(plan["kind"]))
                    metrics["lMin_uH"] = fmt(lmin * 10**6)
                    if "inductor_uH" in m:
                        ind = m["inductor_uH"] * D("1e-6")
                        check("L_EFFECTIVE", ind >= lmin)
                        di = ripple(vin, v, ind, fs)
                        check("CCM_DOMAIN", current > di / 2)
                        check("PEAK_LIMIT", current + di / 2 < spec("switchLimit", "min"))
                        metrics["di_A"] = fmt(di)
                    if "cin_uF" in m:
                        check("CIN_EFFECTIVE", m["cin_uF"] * D("1e-6") > spec("cinEffective", "min"))
                        if "cin_esr_mOhm" in m:
                            dv = (
                                current / (4 * fs * m["cin_uF"] * D("1e-6"))
                                + current * m["cin_esr_mOhm"] / 1000
                            )
                            metrics["inputRipple_V"] = fmt(dv)
                            check("INPUT_RIPPLE", dv <= D(plan["inputRipple"]))
                    if "cout_uF" in m:
                        ce = m["cout_uF"] * D("1e-6")
                        check("CROSSOVER", crossover(low, ce) < spec("crossover", "max"))
                        if "cout_esr_mOhm" in m:
                            esr = m["cout_esr_mOhm"] / 1000
                            if step:
                                budget = vo * D(step.maxDeviation) - step_i * esr
                                check("STEP_CAP", budget > 0 and ce >= cstep(step_i, fs, budget))
                            if "inductor_uH" in m and allowed:
                                budget = allowed - di * esr
                                check("OUTPUT_RIPPLE", budget > 0 and ce >= cripple(di, fs, budget))
                else:
                    missing.append("feedback_envelope")
        rows.append(
            {
                "case": cid,
                "vin": vs,
                "ambient": ta,
                "current": amps,
                "mode": LABELS[mode],
                "status": "FAIL" if failures else "UNKNOWN" if missing else "PASS",
                "failed": failures,
                "missing": missing,
                "metrics": metrics,
                "source": raw_hash,
                "measurements": {k: fmt(v) for k, v in m.items()},
            }
        )
    counts = {k: sum(x["status"] == k for x in rows) for k in ["PASS", "FAIL", "UNKNOWN"]}
    return {
        "selectionId": selection,
        "template": csv_template(points),
        "rows": rows,
        "counts": counts,
        "evidenceDigest": sha256(text.encode("utf8")).hexdigest() if text else None,
        "status": "FAIL" if counts["FAIL"] else "UNKNOWN" if counts["UNKNOWN"] or not rows else "PASS",
        "release": False,
    }


def geometry(rows, selection):
    ic = next(i for i in selection["items"] if i["role"] == "IC")
    (rec,) = [m for r in rows if r["id"] == ic["part"]["lcscId"] for m in r["list"]]
    pads = sorted(rec["pads"], key=lambda a: int(a["padNumber"]))
    if len(pads) != 6 or [p["padNumber"] for p in pads] != list("123456"):
        raise ValueError("PAD_SEQUENCE")
    result = []
    for i, p in enumerate(pads):
        if p["rotation"] % 180 or p["shape"] != "RECT":
            raise ValueError("PAD_ORIENTATION")
        x, y, w, h = (D(str(p[k])) * D("0.0254") for k in ("x", "y", "width", "height"))
        direction = -1 if i < 3 else 1
        xt = D("0.95") * [-1, 0, 1, 1, 0, -1][i]
        yt = D("1.35") * direction
        # Centered outline, maximum lead span 3.05, width 0.50 mm; not solder process criteria.
        result.append(
            {
                "pin": p["padNumber"],
                "actual": list(map(fmt, (x, y, w, h))),
                "example": list(map(fmt, (xt, yt, D("0.60"), D("1.10")))),
                "shiftMm": list(map(fmt, (xt - x, yt - y))),
                "toeExtensionMm": fmt(direction * y + h / 2 - D("3.05") / 2),
                "sideExtensionMm": fmt(w / 2 - D("0.50") / 2 - abs(x - xt)),
            }
        )
    return {
        "pads": result,
        "unit": "mm",
        "state": "REVIEW_REQUIRED",
        "footprint": rec["footprint"]["uuid"],
        "inputDigest": digest(pads),
        "evidence": "SLVSD26C DDC0006A pp.28–29, centered nominal alignment",
    }
