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


def main(argv=None):
    import argparse
    import json
    from zipfile import BadZipFile

    from packages.circuit_ir.protected import bom_csv
    from packages.simulation.protected import CASCADE, DEFAULT

    parser = argparse.ArgumentParser(
        description="Run TPS54202 PSpice qualification and bounded C4/C6 tuning"
    )
    parser.add_argument(
        "--cascade",
        action="store_true",
        help="select the cascade example BOM (same standalone Buck bench)",
    )
    args = parser.parse_args(argv)
    topology = "cascade" if args.cascade else "parallel"
    report = {"topology": topology, "productionReady": False, "scope": "12V to 5V standalone Buck"}
    try:
        sheet, trials = tune(CASCADE if args.cascade else DEFAULT, topology)
    except (BadZipFile, OSError, KeyError, RuntimeError, ValueError) as exc:
        print(
            json.dumps(
                report | {"error": str(exc) if isinstance(exc, ValueError) else type(exc).__name__}
            )
        )
        return 2
    report["trials"] = trials
    if sheet:
        report["selection"] = sheet["protection"]["proposal"]
        report["bomCsv"] = bom_csv(sheet)
    print(json.dumps(report, indent=2, allow_nan=False))
    if sheet:
        return 0
    return 1 if trials and trials[-1]["result"]["simulation"] == "COMPLETED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
