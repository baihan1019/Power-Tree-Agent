"""Fixed bench comparison. The ngspice branch never loads the TI library."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from packages.simulation.pspice import read_trace
from packages.simulation.startup import DEFAULT, cold_deck
from packages.simulation.step_bench import auto_circuit


def fingerprint():
    return hashlib.sha256(auto_circuit().encode("ascii")).hexdigest()


def reference_deck(step):
    if step not in (25, 50):
        raise ValueError("REFERENCE_STEP")
    base = cold_deck(DEFAULT, False, 12, 3300, "4.7", bank="wide")
    pwm = base[base.index("Vramp ") : base.index("L1 sw1")].replace("bfb", "fb").replace("sw1", "sw")
    lines = []
    for line in auto_circuit().splitlines():
        if line.startswith((".LIB ", ".WIDTH ", ".PRINT ", ".OPTIONS ")):
            continue
        if line.startswith("Xbuck "):
            lines.append(
                pwm
                + """Rbootstrap boot sw 1G
Bpull 0 en I=v(vin)>.01 ? (v(en)>1.21 ? 2.25u : .7u) : 0
Bss 0 soft I=v(en)>1.21 ? 200u : 0
Css soft 0 1u
Rsoft soft 0 1G
Blimit ss 0 V=min(1,max(0,v(soft)))"""
            )
        elif line.startswith(".TRAN "):
            lines.append(f""".options method=gear reltol=.001 itl4=120
.save v(out) v(sw) i(L1) v(en)
.tran {step}n 16m 0 {step}n
.control
set num_threads=1
set wr_singlescale
set numdgt=10
run
wrdata trace.dat v(out) v(sw) i(L1) v(en)
quit
.endc""")
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def simulate(step=50):
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        raise RuntimeError("NO_SIMULATOR")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "ref.cir").write_text(reference_deck(step), encoding="ascii")
        result = subprocess.run(
            [exe, "-n", "-b", "-o", "log", "ref.cir"],
            cwd=folder,
            timeout=150,
            check=False,
            capture_output=True,
        )
        log = (folder / "log").read_text(errors="replace").lower()
        if result.returncode or any(
            x in log for x in ("error:", "fatal", "aborted", "timestep too small")
        ):
            raise RuntimeError("REFERENCE_FAILED")
        trace = folder / "ref.out"
        with trace.open("wb") as f, (folder / "trace.dat").open("rb") as raw:
            f.write(b"TIME V(OUT) V(SW) I(L1) V(EN)\n")
            shutil.copyfileobj(raw, f)
        metrics = read_trace(trace, step=True, auto_en=True)
    return {
        "model": "PWM_SURROGATE",
        "stepNs": step,
        "metrics": metrics,
        "benchSHA256": fingerprint(),
        "productionReady": False,
    }


def compare(reference, other):
    if (
        reference.get("model") != "PWM_SURROGATE"
        or reference.get("benchSHA256") != fingerprint()
        or other.get("benchSHA256") != reference["benchSHA256"]
    ):
        raise ValueError("COMPARISON_DRIFT")
    if other.get("simulation") != "COMPLETED" or other.get("backend") != "PSpice":
        raise ValueError("NATIVE_INCOMPLETE")
    a = reference["metrics"]
    return {
        "nativeMinusPWM": {
            key: other[key] - a[key]
            for key in (
                "minAfter14msV",
                "maxV",
                "peakA",
                "droopMV",
                "overshootMV",
                "marginMV",
                "endV",
                "enCrossingS",
            )
        },
        "productionReady": False,
    }


if __name__ == "__main__":
    print(json.dumps(simulate(), indent=2))
