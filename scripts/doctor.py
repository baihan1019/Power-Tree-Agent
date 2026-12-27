import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

out = Path("docs/milestones/M1")


def save(name, obj):
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf8")


def probe():
    spice = shutil.which("ngspice_con") or shutil.which("ngspice")
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder)

        def run(net):
            (p / "test.cir").write_text(net, encoding="ascii")
            r = subprocess.run(
                [spice, "-n", "-b", "test.cir"], cwd=p, capture_output=True, timeout=60, check=False
            )
            return (r.stdout + r.stderr).decode(errors="replace")

        log = run("""RC step benchmark
V1 in 0 pulse(0 1 0 1n 1n 10m 20m)
R1 in out 1k
C1 out 0 1u
.tran 1u 2m
.measure tran at_tau find v(out) at=1m
.end
""")
        v = float(next(x.split("=")[1].split()[0] for x in log.splitlines() if x.startswith("at_tau")))
        ref = 1 - math.exp(-1)
        err = abs(v - ref) / ref
        save(
            "rc-report.json",
            {"measured": v, "expected": ref, "relativeError": err, "passed": err <= 0.01},
        )
        assert err <= 0.01
        z = Path("work/ti.zip")
        if z.exists():
            lib = zipfile.ZipFile(z).read("TPS54202_PSPICE_TRANS/TPS54202_TRANS.LIB")
            import re

            if (
                hashlib.sha256(lib).hexdigest()
                != "2410b7f6f64162ffe6c3ca94565396870aa55e4cafbeccd2382bc2471d933d3d"
            ):
                raise ValueError("Unreviewed model file")

            assert not re.search(rb"(?im)^\s*\.(control|include|lib|shell|exec|osdi)", lib)
            (p / "chip.lib").write_bytes(lib)
            (p / ".spiceinit").write_text("set ngbehavior=ps\n")
            net = """TI datasheet example compatibility only
.include chip.lib
V1 vin 0 12
X1 0 sw vin fb en boot TPS54202_TRANS
Ren vin en 100k
Rdown en 0 33k
Cb boot sw 100n
L1 sw out 15u
Co out 0 44u
Rt out fb 100k
Rb fb 0 13.3k
Cf out fb 75p
Rl out 0 2.5
.tran 1u 8m
.meas tran finalv find v(out) at=8m
.end
"""
            log = run(net)
            save(
                "ti-probe.json",
                {
                    "source": "https://www.ti.com/lit/zip/SLVMBJ5",
                    "sha256": hashlib.sha256(lib).hexdigest(),
                    "netlist": net,
                    "measured": "finalv " in log,
                    "log": re.sub(r"[0-9a-fA-F]{40,}", "[model data omitted]", log[-1100:]),
                },
            )


def main():
    capabilities = {
        "python": platform.python_version(),
        "edaInstalled": bool(shutil.which("lceda-pro")),
        "spiceInstalled": bool(shutil.which("ngspice_con")),
    }
    print(capabilities)
    if "--test" in sys.argv:
        save("doctor.json", capabilities)
        probe()


if __name__ == "__main__":
    main()
