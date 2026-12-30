"""Only a completed TI waveform may select a component pair."""

from packages.circuit_ir.protected import protected
from packages.simulation.pspice import run


def tune(fields, topology):
    trials = []
    for pf in (3300, 2200, 1500):
        try:
            sheet = protected(fields, topology, pf)
        except ValueError as exc:
            if str(exc) == "TI_LOOP_BLOCKED":
                continue
            raise
        p = sheet["protection"]["proposal"]
        if p["bank"]["lowUF"] != 143.655685 or p["shuntOhm"] != 66500:
            raise ValueError("TI_BENCH_DRIFT")
        r = run(auto_en=True, each_pf=pf)
        trials.append({"eachPF": pf, "code": p["eachCode"], "minPM": p["minPM"], "result": r})
        if r["simulation"] != "COMPLETED":
            break
        if r["passed"]:
            return sheet, trials
        # Cff can't repair an invalid enable sequence or missing switching.
        if (
            not 0.00155 < (r["enCrossingS"] or 0) < 0.008
            or r["preEnablePeakV"] > 0.05
            or r["switchRangeV"][0] >= 1
            or r["switchRangeV"][1] <= 10.8
        ):
            break
    return None, trials
