"""Read one of the two four-channel PSpice tables, never fill gaps."""

import math
import re

from packages.simulation.ti_tree import PROBES

RAILS = {"v5": 5.0, "v33": 3.3, "v12": 12.0}
FAIL = re.compile(
    r"\b(?:ERROR|FATAL|ABORTED|Interrupt)\b|convergence problem|time step too small", re.IGNORECASE
)


def rows(path, profile):
    header = ["TIME", *PROBES[profile].translate(str.maketrans("", "", "[]")).upper().split()]
    if not path.is_file() or path.stat().st_size > 64 * 1024**2:
        raise ValueError("TI_TREE_OUTPUT")
    active = done = False
    count = 0
    last = None
    with path.open(encoding="latin1") as stream:
        for line in stream:
            if FAIL.search(line):
                raise ValueError("TI_TREE_SOLVER")
            if line.upper().split() == header:
                if done:
                    raise ValueError("TI_TREE_MULTIPLE")
                active = True
                continue
            if line.strip() == "JOB CONCLUDED":
                if not active or done:
                    raise ValueError("TI_TREE_HEADER")
                active = False
                done = True
                continue
            if not active or not line.strip():
                continue
            try:
                t, a, b, c, d = map(float, line.upper().replace("D", "E").split())
            except ValueError as exc:
                raise ValueError("TI_TREE_ROW") from exc
            if (
                not all(map(math.isfinite, (t, a, b, c, d)))
                or (last is None and t != 0)
                or (last is not None and not 0 < t - last <= 5.2e-8)
                or t > 0.01600001
            ):
                raise ValueError("TI_TREE_TIME")
            last = t
            count += 1
            yield t, a, b, c, d
    if not done or count < 320001 or last is None or abs(last - 0.016) > 1e-8:
        raise ValueError("TI_TREE_TRUNCATED")


def rails(path):
    errors = []
    peaks = [-math.inf] * 3
    lows = [math.inf] * 3
    rise = [None] * 3
    peak = 0
    count = 0
    for t, a, b, c, i in rows(path, "rails"):
        voltages = (a, b, c)
        if not count and max(map(abs, voltages)) > 0.05:
            errors.append("PRECHARGE")
        count += 1
        peak = max(peak, abs(i))
        for j, target in enumerate(RAILS.values()):
            v = voltages[j]
            peaks[j] = max(peaks[j], v)
            if rise[j] is None and v >= 0.9 * target:
                rise[j] = t * 1000
            if t >= 0.014:
                lows[j] = min(lows[j], v)
    result = {}
    for j, (key, target) in enumerate(RAILS.items()):
        margin = 1000 * min(lows[j] - 0.95 * target, 1.05 * target - peaks[j])
        result[key] = {
            "minAfter14msV": lows[j],
            "maxV": peaks[j],
            "endV": voltages[j],
            "marginMV": margin,
            "rise90MS": rise[j],
        }
        if (
            margin < (10 if key == "v5" else 0)
            or abs(voltages[j] - target) > 0.03 * target
            or rise[j] is None
        ):
            errors.append(key)
    if not 0 < peak <= 0.45:
        errors.append("L2_PEAK")
    return {"samples": count, "rails": result, "peakL2A": peak, "errors": errors}


def supply(path):
    peak = source = enable = 0
    crossing = ready = None
    count = 0
    errors = set()
    for t, i1, current, vin, en in rows(path, "supply"):
        count += 1
        peak = max(peak, abs(i1))
        source = max(source, -current)
        enable = max(enable, en)
        if en >= 1.21 and crossing is None:
            crossing = t * 1000
            ready = vin
        if en < -0.1 or en >= 5.5 or (crossing is not None and en < 1.19):
            errors.add("EN_RANGE")
        if t >= 0.014 and not 11.4 <= vin <= 12.6:
            errors.add("VIN")
    if crossing is None or not 1.55 < crossing < 8 or ready < 11.76:
        errors.add("ENABLE")
    if not 0 < source <= 2:
        errors.add("INRUSH")
    if not 0 < peak < 2.5:
        errors.add("L1_PEAK")
    return {
        "samples": count,
        "peakL1A": peak,
        "inputPeakA": source,
        "enPeakV": enable,
        "enCrossingMS": crossing,
        "vinAtEnableV": ready,
        "errors": sorted(errors),
    }
