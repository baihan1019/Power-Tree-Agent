"""Closed-loop educational averaged buck surrogate, deliberately not a TI model."""

import itertools
import math
import shutil
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path

from packages.circuit_ir.candidate import verify
from packages.guardrails.policy import authorize

MODEL = """* Port order GND SW VIN FB EN BOOT
.subckt study g sw vi fb en boot
Rnc en g 1e12
Rboot boot sw 1e8
Vr ramp g PWL(0 0 1m 1)
Berr err g V=0.596*v(ramp)-v(fb)
Gint g z err g 30000
Cint z g 1
Rint z g 1e6
Bdrv drive g V=min(v(vi),max(0,5*v(ramp)+20*v(err)+v(z)-1.5*i(Vsense)))
Vsense drive sw 0
.ends study
"""
FAULTS = {"INDUCTANCE": ("L1", "0.000001"), "CAPACITY": ("C2", "0.0000001"), "DIVIDER": ("R1", "130000")}


def deck(candidate, vin, fault=None):
    verify(candidate)
    if type(vin) is not int or vin not in (9, 12, 16) or fault not in (None, *FAULTS):
        raise ValueError("SCENARIO")
    ir = candidate["ir"]
    pins = {
        (p["instanceId"], p["pin"]): ("0" if n["name"] == "GND" else n["name"].lower())
        for n in ir["nets"]
        for p in n["endpoints"]
    }
    pins[("inst_u1", "5")] = "en"
    lines = [
        "TB2 average model study only",
        MODEL,
        f"Vin vin 0 {vin}",
        "Iload vout 0 PWL(0 0 1m 0.1 3m 0.1 3.01m 0.8 5.01m 0.8 5.02m 0.1 7m 0.1)",
    ]
    for obj in ir["instances"]:
        ref = obj["refdes"]
        order = "123456" if ref == "U1" else "12"
        nodes = " ".join(pins[obj["id"], n] for n in order)
        if ref == "U1":
            lines.append("XU1 " + nodes + " study")
        else:
            value = obj["value"]["value"]
            if fault and FAULTS[fault][0] == ref:
                value = FAULTS[fault][1]
            lines.append(f"{ref} {nodes} {Decimal(value):e}")
    return "\n".join(lines + [".options filetype=ascii", ".save v(vout)", ".tran 1u 7m 0 1u", ".end", ""])


def metrics(trace, target=5):
    if (
        len(trace) < 6900
        or trace[0][0] > 1e-6
        or trace[-1][0] < 0.00699999
        or not all(math.isfinite(t) and math.isfinite(v) for t, v in trace)
        or any(not 0 < t2 - t <= 1.01e-6 for (t, _), (t2, _) in itertools.pairwise(trace))
    ):
        raise ValueError("INVALID_TRACE")

    def window(a, b):
        return [(t, v) for t, v in trace if a <= t <= b]

    out = {}
    for name, a, b in [("light", 0.0025, 0.00299), ("full", 0.0045, 0.005), ("return", 0.0065, 0.007)]:
        vals = [v for t, v in window(a, b)]
        out[name] = {
            "meanV": sum(vals) / len(vals),
            "spanV": max(vals) - min(vals),
            "inside": min(vals) >= target * 0.97 and max(vals) <= target * 1.03,
        }
    for name, a, b in [("start", 0, 0.00299), ("rise", 0.003, 0.00501), ("fall", 0.00501, 0.007)]:
        values = window(a, b)
        last = max((i for i, (_, v) in enumerate(values) if abs(v - target) > target * 0.03), default=-1)
        recover = None if last == len(values) - 1 else (values[last + 1][0] - a) * 1e3
        peak = max(abs(v - target) for t, v in values)
        out[name] = {"deviationV": peak, "recoverMs": recover, "maxV": max(v for t, v in values)}
    out["withinStudyLimits"] = all(out[k]["inside"] for k in ("light", "full", "return")) and all(
        out[k]["deviationV"] <= target * 0.05
        and out[k]["recoverMs"] is not None
        and out[k]["recoverMs"] <= 1
        for k in ("rise", "fall")
    )
    return out


def simulate(candidate, vin, folder, fault=None):
    authorize("AVERAGE_BENCH")
    net = deck(candidate, vin, fault)
    return _bench(net, vin, folder, fault, 5)


def _bench(net, vin, folder, fault, target):
    authorize("AVERAGE_BENCH")
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        raise RuntimeError("NO_SIMULATOR")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "case.cir").write_text(net, encoding="ascii")
        with (root / "log.txt").open("wb") as log:
            proc = subprocess.Popen(
                [exe, "-n", "-b", "-r", "trace.raw", "case.cir"],
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(200):
                    if sum(p.stat().st_size for p in root.iterdir()) > 4_000_000:
                        raise RuntimeError("SIZE")
                    try:
                        proc.wait(timeout=0.05)
                        break
                    except subprocess.TimeoutExpired:
                        pass
                else:
                    raise RuntimeError("TIMEOUT")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        if sum(p.stat().st_size for p in root.iterdir()) > 4_000_000:
            raise RuntimeError("SIZE")
        folder.mkdir(parents=True, exist_ok=True)
        for path in root.iterdir():
            if path.name in {"case.cir", "log.txt", "trace.raw"}:
                shutil.copyfile(path, folder / path.name)
        log = (root / "log.txt").read_text(errors="replace").lower()
        if proc.returncode or any(
            word in log for word in ("aborted", "fatal", "timestep too small", "error:")
        ):
            raise RuntimeError("NONCONVERGENCE")
        raw = (root / "trace.raw").read_text(encoding="ascii")
    header, values = raw.split("Values:", 1)
    if "v(vout)" not in header or "Transient Analysis" not in header:
        raise ValueError("TRACE_CHANNEL")
    fields = values.split()
    if len(fields) % 3 or any(int(fields[i]) != i // 3 for i in range(0, len(fields), 3)):
        raise ValueError("TRACE_FORMAT")
    trace = [(float(fields[i + 1]), float(fields[i + 2])) for i in range(0, len(fields), 3)]
    return {
        "vin": vin,
        "fault": fault,
        "metrics": metrics(trace, target),
        "wave": [[t * 1000, v] for t, v in trace[::10] + [trace[-1]]],
        "points": len(trace),
        "deviceVerdict": "UNKNOWN",
    }
