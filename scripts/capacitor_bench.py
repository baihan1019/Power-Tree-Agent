"""Passive CCM ripple check only. Never includes a chip library or user netlist."""

import csv
import json
import re
import shutil
import subprocess
import tempfile
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

from packages.components.service import run
from packages.engineering.buck import CTX
from packages.guardrails.policy import authorize

RELATIVE_TOLERANCE = D("0.001")


def deck(vin, vo, hz, di, cap, esr):
    if not (
        0 < vo < vin <= 28 and 390000 <= hz <= 630000 and 0 < di < 5 and 0 < cap < 1 and 0 <= esr < 1
    ):
        raise ValueError("OUTSIDE_FIXED_BENCH")
    period = 1 / hz
    peak = vo / vin * period
    samples = []
    for n in range(4):
        samples.extend([f"{n * period:.14e} {-di / 2:.14e}", f"{n * period + peak:.14e} {di / 2:.14e}"])
    samples.append(f"{4 * period:.14e} {-di / 2:.14e}")
    return f"""Passive triangular current, fixed numeric inputs only
I1 0 out PWL({" ".join(samples)})
R1 out internal {esr:.14e}
C1 internal 0 {cap:.14e} ic=0
Rbleed internal 0 1e9
.tran {period / 2000:.14e} {4 * period:.14e} 0 {period / 2000:.14e} uic
.measure tran vpp pp v(out) from={period:.14e} to={3 * period:.14e}
.end
"""


def main():
    authorize("CAPACITOR_BENCH")
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        raise SystemExit(2)
    root = Path("docs/milestones/M3.2/passive")
    root.mkdir(parents=True, exist_ok=True)
    data = run(revised=True)[1]
    result = data["result"]
    by_id = {c["id"]: c for c in result["corners"] if "_full_" in c["id"]}
    worst = {}
    for s in result["steps"]:
        if s["metric"] != "ccmRipple" or not s["result"] or s["cornerId"] not in by_id:
            continue
        c = by_id[s["cornerId"]]
        vin = D(c["vin"]["value"])
        di = D(s["result"]["value"])
        if vin not in worst or di > worst[vin][0]:
            worst[vin] = (di, c)
    if len(worst) != 3:
        raise ValueError("COVERAGE")
    nominal = D(data["audit"]["banks"]["Cout"]["nominalF"])
    output = []
    with localcontext(CTX), tempfile.TemporaryDirectory() as tmp:
        for vin, (di, c) in sorted(worst.items()):
            vo = D(c["overrides"]["vo"]["value"])
            hz = D(c["overrides"]["fs"]["value"])
            for fraction in map(D, ["1", "0.5", "0.4"]):
                cap = nominal * fraction
                for esr in map(D, ["0.000000001", "0.01"]):
                    net = deck(vin, vo, hz, di, cap, esr)
                    name = f"case_{len(output) + 1:02d}"
                    (root / (name + ".cir")).write_text(net, encoding="ascii")
                    (Path(tmp) / "passive.cir").write_text(net, encoding="ascii")
                    r = subprocess.run(
                        [exe, "-n", "-b", "passive.cir"],
                        cwd=tmp,
                        timeout=10,
                        capture_output=True,
                        check=True,
                    )
                    log = (r.stdout + r.stderr).decode(errors="replace")
                    match = re.search(r"(?im)^vpp\s*=\s*([+.\de-]+)", log)
                    if not match or "aborted" in log.lower():
                        raise ValueError(log[-240:])
                    measured = D(match[1])
                    ideal = di / (8 * hz * cap)
                    upper = ideal + di * esr
                    if (
                        not ideal * (1 - RELATIVE_TOLERANCE)
                        <= measured
                        <= upper * (1 + RELATIVE_TOLERANCE)
                    ):
                        raise ValueError("OUTSIDE_ANALYTIC_INTERVAL")
                    output.append(
                        {
                            "case": name,
                            "corner": c["id"],
                            "vin_V": vin,
                            "retention": fraction,
                            "assumed_esr_ohm": esr,
                            "simulated_Vpp": measured,
                            "ideal_Vpp": ideal,
                            "upper_Vpp": upper,
                            "relative_to_ideal": abs(measured / ideal - 1),
                            "component_verified": False,
                        }
                    )
    with (root / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    summary = {
        "selection": data["bom"]["selectionId"],
        "runs": len(output),
        "maxIdealRelativeError": str(
            max(r["relative_to_ideal"] for r in output if r["assumed_esr_ohm"] < D("1e-8"))
        ),
        "relativeTolerance": str(RELATIVE_TOLERANCE),
        "model": "triangular-current capacitor only",
        "fullConverter": "UNKNOWN",
    }
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(summary)


if __name__ == "__main__":
    main()
