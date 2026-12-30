"""Run only the hash-pinned TPS54202 bench with a locally installed Cadence CLI."""

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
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


def read_trace(path, *, step=False, delayed=False, auto_en=False):
    offset = 0.008 if auto_en else 0.002 if delayed else 0
    header = ["TIME", "V(OUT)", "V(SW)", "I(L1)"]
    pattern = ROW
    crossing = None
    max_en = 0
    if auto_en:
        header.append("V(EN)")
        pattern = re.compile(r"\s*" + r"\s+".join([f"({NUMBER})"] * 5) + r"\s*")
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
            if line.upper().split() == header:
                active = True
                continue
            match = pattern.fullmatch(line) if active else None
            if not match:
                if (
                    active
                    and re.match(r"\s*(?:[+-]?(?:\d|\.\d)|nan\b|inf\b)", line, re.IGNORECASE)
                    and re.search(r"\b(?:NaN|Inf(?:inity)?)\b|\*{3,}", line, re.IGNORECASE)
                ):
                    raise ValueError("PSPICE_TRACE")
                continue
            t, v, sw, i, *extra = (float(x.upper().replace("D", "E")) for x in match.groups())
            if (
                not all(map(math.isfinite, (t, v, sw, i)))
                or t < 0
                or (previous is None and (t > 1e-7 or abs(v) > 0.05))
                or (previous is not None and not 0 < t - previous <= 2e-7)
            ):
                raise ValueError("PSPICE_TRACE")
            if auto_en:
                en = extra[0]
                if not math.isfinite(en) or en < -0.1 or en > 5.5 or (crossing is not None and en < 1.1):
                    raise ValueError("PSPICE_EN_RANGE")
                max_en = max(max_en, en)
                if crossing is None and en >= 1.21:
                    crossing = t
            if (not auto_en and t < offset) or (auto_en and en < 1.1):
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

    if auto_en:
        result["minAfter14msV"] = result.pop("minAfter6msV")
        result.update(preEnablePeakV=pre_enable_peak, enPeakV=max_en, enCrossingS=crossing)
        result["passed"] = (
            result["passed"]
            and crossing is not None
            and 0.00155 < crossing < 0.008
            and pre_enable_peak <= 0.05
        )
    elif delayed:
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


def ti_engine():
    roots = [Path(drive + "/Cadence/PSpiceTI") for drive in ("C:", "D:", "E:")]
    if os.name == "nt":
        import winreg

        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for sub in (
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
            ):
                try:
                    with winreg.OpenKey(hive, sub) as root:
                        for j in range(winreg.QueryInfoKey(root)[0]):
                            try:
                                with winreg.OpenKey(root, winreg.EnumKey(root, j)) as key:
                                    if winreg.QueryValueEx(key, "DisplayName")[0] == "PSpice for TI":
                                        roots.insert(
                                            0, Path(winreg.QueryValueEx(key, "InstallLocation")[0])
                                        )
                            except OSError:
                                continue
                except OSError:
                    continue
    for root in roots:
        exe = root / "tools/bin/pspice.exe"
        if (
            root.is_absolute()
            and exe.is_file()
            and (root / "tools/bin/Capture.exe").is_file()
            and not exe.resolve().is_relative_to(Path.cwd().resolve())
        ):
            return str(exe.resolve())
    return None


def find_cli():
    choices = [ti_engine(), shutil.which("psp_cmd.exe")]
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


def print_nodes(bench):
    # Cadence interprets V(out) as a device voltage. Brackets force node semantics.
    return re.sub(r"V\((out|sw|en)\)", r"V([\1])", bench)


TI_OPTIONS = "NUMDGT=8 RELTOL=.003 ABSTOL=10n VNTOL=10u ITL4=200 METHOD=GEAR"


def render(bench):
    deck = print_nodes(bench)
    if "onboard RC EN" in bench:
        deck = deck.replace("NUMDGT=8", TI_OPTIONS)
    return deck


def execute(args, root, startup, *, timeout_s=3600):
    # TI may leave a modal error dialog open. Observe only this run's output.
    output = root / "startup.out"
    deadline = time.monotonic() + timeout_s
    with subprocess.Popen(
        args, cwd=root, startupinfo=startup, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as proc:
        try:
            while proc.poll() is None:
                if time.monotonic() > deadline:
                    raise ValueError("PSPICE_TIMEOUT")
                if output.is_file():
                    with output.open("rb") as log:
                        log.seek(max(0, output.stat().st_size - 65536))
                        tail = log.read()
                    if b"ERROR(ORPSIM-" in tail or b"**** Interrupt ****" in tail:
                        raise ValueError(
                            "PSPICE_CONVERGENCE" if b"ORPSIM-15138" in tail else "PSPICE_ERROR"
                        )
                time.sleep(1)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if proc.returncode:
            raise ValueError("PSPICE_EXIT")
    if not output.is_file():
        raise ValueError("PSPICE_NO_OUTPUT")
    with output.open("rb") as log:
        log.seek(max(0, output.stat().st_size - 65536))
        if b"JOB CONCLUDED" not in log.read():
            raise ValueError("PSPICE_INCOMPLETE")


def run(*, step=False, protected=False, auto_en=False, each_pf=3300):
    data = library()
    report = verify(data) | {"bench": "12V 800mA 188uF standalone", "passed": False}
    bench = BENCH
    if protected or auto_en:
        from packages.simulation.step_bench import auto_circuit, protected_circuit

        step = True
        bench = auto_circuit(each_pf) if auto_en else protected_circuit()
        report["bench"] = "12V delayed EN, shunted trim, 160-800-160mA standalone"
    elif step:
        from packages.simulation.step_bench import circuit

        bench = circuit()
        report["bench"] = "12V 160-800-160mA low-C standalone"
    if auto_en:
        report["bench"] = "12V onboard RC EN, low-C standalone"
    report["benchSHA256"] = hashlib.sha256(bench.encode("ascii")).hexdigest()
    exe = find_cli()
    if not exe or Path(exe).resolve().is_relative_to(Path.cwd().resolve()):
        return report | {"reason": "NO_INSTALLED_PSP_CMD"}
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        (root / "TPS54202_TRANS.LIB").write_bytes(data)
        deck = root / "startup.cir"
        ti = Path(exe).name.lower() == "pspice.exe"
        report["engine"] = "PSpice for TI" if ti else "psp_cmd"
        rendered = render(bench)
        deck.write_text(rendered, encoding="ascii")
        report["netlistSHA256"] = hashlib.sha256(rendered.encode("ascii")).hexdigest()
        report["options"] = next(line for line in rendered.splitlines() if line.startswith(".OPTIONS"))
        args = [exe, "/r", "/e", deck.name] if ti else [exe, "-r", str(deck)]
        startup = None
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
        try:
            execute(args, root, startup)
            return (
                report
                | read_trace(root / "startup.out", step=step, delayed=protected, auto_en=auto_en)
                | {"simulation": "COMPLETED"}
            )
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            return report | {
                "simulation": "FAILED",
                "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__,
            }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
