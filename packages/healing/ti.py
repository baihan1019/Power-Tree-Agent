"""Only a completed TI waveform may select a component pair."""

from packages.circuit_ir.protected import CAPS, digest, protected
from packages.simulation.protected import CASCADE, DEFAULT
from packages.simulation.pspice import run
from packages.simulation.ti_native import run_tree

PINS = {
    "parallel": "5501430c915cc0e6e0d33ea2d9a2effdfcda1f3ed3974c91a0a7d6f51e6d98e7",
    "cascade": "085c7c0e07d8b494dfb90bf1537ec06cd967f58b840806eebde975ab258ea73e",
}
FIXED_BOM = "1401585addf6dbbfdceb9ebad00bbeeb3106c62cdac14c532d40d6dde9ed1260"


def check_tree(sheet, topology, pf):
    # Pinned against the reviewed pin map and every BOM value other than the tuning pair.
    bom = sheet["calculation"]["candidates"][0]["bom"]
    fixed = {r["ref"]: (r["code"], r["value"]) for r in bom if r["ref"] not in ("C4", "C6")}
    pair = {r["ref"]: (r["code"], r["value"]) for r in bom if r["ref"] in ("C4", "C6")}
    proposal = sheet["protection"]["proposal"]
    if (
        len(bom) != 41
        or digest(sheet["pins"]) != PINS[topology]
        or digest(fixed) != FIXED_BOM
        or pair != {ref: (proposal["eachCode"], CAPS[pf][1]) for ref in ("C4", "C6")}
    ):
        raise ValueError("TI_TREE_BOM_DRIFT")


def tune(fields, topology, *, tree=False, margin55=False, force=False):
    if (margin55 or force) and not tree:
        raise ValueError("TI_TREE_REQUIRED")
    if tree and fields != (CASCADE if topology == "cascade" else DEFAULT):
        raise ValueError("TI_TREE_REFERENCE_ONLY")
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
        if tree:
            check_tree(sheet, topology, pf)
            if margin55 and p["minPM"] < 55:
                trials.append(
                    {
                        "eachPF": pf,
                        "code": p["eachCode"],
                        "minPM": p["minPM"],
                        "requiredPM": 55,
                        "result": {
                            "simulation": "NOT_RUN",
                            "reason": "PHASE_MARGIN",
                            "passed": False,
                            "productionReady": False,
                        },
                    }
                )
                continue
            r = run_tree(topology, pf, force=True) if force else run_tree(topology, pf)
        else:
            r = run(auto_en=True, each_pf=pf)
        trials.append({"eachPF": pf, "code": p["eachCode"], "minPM": p["minPM"], "result": r})
        if tree:
            trials[-1]["requiredPM"] = 55 if margin55 else 50
        if r["simulation"] != "COMPLETED":
            break
        if r["passed"]:
            return sheet, trials
        if tree:
            if not r["errors"] or set(r["errors"]) - {"v5", "v33", "v12", "L1_PEAK", "L2_PEAK"}:
                break
            continue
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

    parser = argparse.ArgumentParser(
        description="Run TPS54202 PSpice qualification and bounded C4/C6 tuning"
    )
    parser.add_argument(
        "--cascade",
        action="store_true",
        help="select the cascade example BOM",
    )
    parser.add_argument(
        "--tree", action="store_true", help="run both four-chip three-rail PSpice measurements"
    )
    parser.add_argument(
        "--margin55",
        action="store_true",
        help="require 55 degrees in the linear PWM screen before PSpice",
    )
    parser.add_argument(
        "--force", action="store_true", help="ignore saved measurements and start a fresh tree study"
    )
    args = parser.parse_args(argv)
    if args.force and not args.tree:
        parser.error("--force requires --tree")
    if args.margin55 and not args.tree:
        parser.error("--margin55 requires --tree")
    topology = "cascade" if args.cascade else "parallel"
    report = {"topology": topology, "productionReady": False, "scope": "12V to 5V standalone Buck"}
    if args.tree:
        report["scope"] = "12V protected three-rail TI study"
    try:
        fields = CASCADE if args.cascade else DEFAULT
        sheet, trials = (
            tune(fields, topology, tree=True, margin55=args.margin55, force=args.force)
            if args.tree
            else tune(fields, topology)
        )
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
