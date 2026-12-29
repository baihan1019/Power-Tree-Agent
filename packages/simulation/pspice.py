"""Run only the hash-pinned TPS54202 bench with a locally installed Cadence CLI."""

import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from packages.simulation.official import DECK, library, verify

# Fixed 12 V resistive-load comparison. Not the coupled power tree.
BENCH = (
    DECK.replace("44u", "188u")
    .replace("103.4k", "103.74k")
    .replace("78p", "6600p")
    .replace(".PROBE", ".OPTIONS NUMDGT=8\n.PRINT TRAN")
)
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?"
ROW = re.compile(r"\s*" + r"\s+".join([f"({NUMBER})"] * 4) + r"\s*")


def read_trace(path, *, step=False, delayed=False):
    offset = 0.002 if delayed else 0
    pre_enable_peak = 0.0
    before = []
    loaded = []
    released = []
    if not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("PSPICE_OUTPUT")
    count = 0
    previous = None
    low = swlow = math.inf
    high = swhigh = peak = -math.inf
    active = False
    with path.open(encoding="latin1") as stream:
        for line in stream:
            if re.search(
                r"\b(?:ERROR|FATAL|ABORTED)\b|convergence problem|time step too small",
                line,
                re.IGNORECASE,
            ):
                raise ValueError("PSPICE_ERROR")
            if line.upper().split() == ["TIME", "V(OUT)", "V(SW)", "I(L1)"]:
                active = True
                continue
            match = ROW.fullmatch(line) if active else None
            if not match:
                if (
                    active
                    and re.match(r"\s*(?:[+-]?(?:\d|\.\d)|nan\b|inf\b)", line, re.IGNORECASE)
                    and re.search(r"\b(?:NaN|Inf(?:inity)?)\b|\*{3,}", line, re.IGNORECASE)
                ):
                    raise ValueError("PSPICE_TRACE")
                continue
            t, v, sw, i = (float(x.upper().replace("D", "E")) for x in match.groups())
            if (
                not all(map(math.isfinite, (t, v, sw, i)))
                or t < 0
                or (previous is None and (t > 1e-7 or abs(v) > 0.05))
                or (previous is not None and not 0 < t - previous <= 2e-7)
            ):
                raise ValueError("PSPICE_TRACE")
            if t < offset:
                pre_enable_peak = max(pre_enable_peak, abs(v))
            if step:
                if 0.0061 + offset <= t < 0.0062 + offset:
                    before.append(v)
                elif 0.0062 + offset <= t < 0.007 + offset:
                    loaded.append(v)
                elif 0.007 + offset <= t:
                    released.append(v)
            count += 1
            previous = t
            high = max(high, v)
            peak = max(peak, i)
            if t >= 0.006 + offset:
                low = min(low, v)
                swlow = min(swlow, sw)
                swhigh = max(swhigh, sw)
    if previous is None or abs(previous - (0.008 + offset)) > 1e-7:
        raise ValueError("PSPICE_INCOMPLETE")
    result = {
        "samples": count,
        "minAfter6msV": low,
        "maxV": high,
        "peakA": peak,
        "switchRangeV": [swlow, swhigh],
        "passed": low >= 4.75 and high <= 5.25 and 0 < peak < 2.5 and swlow < 1 and swhigh > 10.8,
    }

    if delayed:
        result["minAfter8msV"] = result.pop("minAfter6msV")
        result["preEnablePeakV"] = pre_enable_peak
        result["passed"] = result["passed"] and pre_enable_peak <= 0.05
    if step:
        if not before or not loaded or not released:
            raise ValueError("PSPICE_WINDOWS")
        base = sum(before) / len(before)
        result.update(
            droopMV=1000 * (base - min(loaded)),
            overshootMV=1000 * (max(released) - base),
            marginMV=1000 * min(low - 4.75, 5.25 - high),
            endV=released[-1],
        )
        result["passed"] = result["passed"] and result["marginMV"] >= 10 and abs(released[-1] - 5) <= 0.15
    return result


def find_cli():
    choices = [shutil.which("psp_cmd.exe")]
    if os.environ.get("CDSROOT"):
        choices.append(Path(os.environ["CDSROOT"]) / "tools" / "pspice" / "psp_cmd.exe")
    for base in (
        "C:/Cadence",
        "D:/Cadence",
        "C:/Program Files/Cadence",
        "C:/Program Files (x86)/Cadence",
    ):
        choices.extend(sorted(Path(base).glob("*/tools/pspice/psp_cmd.exe")))
    for candidate in choices:
        if candidate:
            path = Path(candidate).resolve()
            if path.is_file() and not path.is_relative_to(Path.cwd().resolve()):
                return str(path)
    return None


def run(*, step=False, protected=False):
    data = library()
    report = verify(data) | {"bench": "12V 800mA 188uF standalone", "passed": False}
    bench = BENCH
    if protected:
        from packages.simulation.step_bench import protected_circuit

        step = True
        bench = protected_circuit()
        report["bench"] = "12V delayed EN, shunted trim, 160-800-160mA standalone"
    elif step:
        from packages.simulation.step_bench import circuit

        bench = circuit()
        report["bench"] = "12V 160-800-160mA low-C standalone"
    exe = find_cli()
    if not exe or Path(exe).resolve().is_relative_to(Path.cwd().resolve()):
        return report | {"reason": "NO_INSTALLED_PSP_CMD"}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "TPS54202_TRANS.LIB").write_bytes(data)
        deck = root / "startup.cir"
        deck.write_text(bench, encoding="ascii")
        try:
            proc = subprocess.run(
                [str(Path(exe).resolve()), "-r", str(deck)],
                cwd=root,
                timeout=600,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            if proc.returncode:
                raise ValueError("PSPICE_EXIT")
            return (
                report
                | read_trace(root / "startup.out", step=step, delayed=protected)
                | {"simulation": "COMPLETED"}
            )
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            return report | {
                "simulation": "FAILED",
                "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__,
            }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
