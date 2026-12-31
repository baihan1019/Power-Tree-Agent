"""Pinned PSpice-only single-rail bench for the optimized bank."""

import argparse
import json
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from packages.simulation.compensate import optimize
from packages.simulation.official import library, verify
from packages.simulation.pspice import BENCH, print_nodes, read_trace, render, run


def circuit():
    proposal = optimize()["proposal"]
    deck = BENCH
    for a, b in [
        ("800 mA nominal", "160-800-160 mA step"),
        ("188u", f"{proposal['bank']['lowUF']}u"),
        ("103.74k", f"{100 + proposal['trimOhm'] / 1000}k"),
        ("6600p", f"{2 * proposal['eachPF']}p"),
        ("Rload out 0 6.25", "Rload out 0 31.25\nIstep out 0 PWL(0 0 6.2m 0 6.21m .64 7m .64 7.01m 0)"),
    ]:
        if deck.count(a) != 1:
            raise ValueError("STEP_BENCH_DRIFT")
        deck = deck.replace(a, b)
    return deck


# This fixed template is immutable. Variable topology and C4/C6 are applied afterwards.
@lru_cache(maxsize=1)
def protected_circuit():
    from packages.simulation.efuse import design
    from packages.simulation.protected import select_design

    row = select_design()["proposal"]
    ramp_end = 0.435 + 12 / design()["nominalSlewVms"]
    deck = BENCH
    for a, b in [
        ("800 mA nominal", "delayed EN load step, prescribed protected VIN"),
        ("100u 12", f"435u 0 {ramp_end:.9f}m 12"),
        ("Ren en 0 1T", "Ven en 0 PWL(0 0 2m 0 2.001m 3.3)"),
        ("188u", f"{row['bank']['lowUF']}u"),
        ("Rtop out fb 103.74k", f"R1 out mid 100k\nR3 mid fb 4020\nR10 mid fb {row['shuntOhm']}"),
        ("Cff out fb 6600p", f"C4 out fb {row['eachPF']}p\nC6 out fb {row['eachPF']}p"),
        ("Rload out 0 6.25", "Rload out 0 31.25\nIstep out 0 PWL(0 0 8.2m 0 8.21m .64 9m .64 9.01m 0)"),
        ("50n 8m", "50n 10m"),
    ]:
        if deck.count(a) != 1:
            raise ValueError("PROTECTED_BENCH_DRIFT")
        deck = deck.replace(a, b)
    return deck


def auto_circuit(each_pf=3300):
    from packages.simulation.enable import RC

    if type(each_pf) is not int or each_pf not in (3300, 2200, 1500):
        raise ValueError("TI_COMPENSATION")
    deck = protected_circuit()
    for ref in ("C4", "C6"):
        key = f"{ref} out fb 3300p"
        if deck.count(key) != 1:
            raise ValueError("TI_BENCH_DRIFT")
        deck = deck.replace(key, f"{ref} out fb {each_pf}p")
    for a, b in [
        ("delayed EN", "onboard RC EN"),
        ("Ven en 0 PWL(0 0 2m 0 2.001m 3.3)", RC),
        ("8.2m 0 8.21m .64 9m .64 9.01m 0", "14.2m 0 14.21m .64 15m .64 15.01m 0"),
        ("50n 10m", "50n 16m"),
        (".PRINT TRAN V(out) V(sw) I(L1)", ".WIDTH OUT=132\n.PRINT TRAN V(out) V(sw) I(L1) V(en)"),
    ]:
        if deck.count(a) != 1:
            raise ValueError("AUTO_EN_BENCH_DRIFT")
        deck = deck.replace(a, b)
    return deck


def choose(protected, auto_en):
    if protected and auto_en:
        raise ValueError("BENCH_MODE")
    return auto_circuit() if auto_en else protected_circuit() if protected else circuit()


def export(protected=False, auto_en=False):
    data = library()
    deck = render(choose(protected, auto_en)).encode("ascii")
    path = Path(
        "outputs/TPS54202-auto-en.zip"
        if auto_en
        else "outputs/TPS54202-protected.zip"
        if protected
        else "outputs/TPS54202-step.zip"
    )
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "x") as z:
        z.writestr("TPS54202_TRANS.LIB", data)
        z.writestr("startup.cir", deck)
    with ZipFile(path) as z:
        if z.read("startup.cir") != deck:
            raise ValueError("STEP_BENCH_DRIFT")
        return verify(z.read("TPS54202_TRANS.LIB"))


def inspect(folder, protected=False, auto_en=False):
    verify((folder / "TPS54202_TRANS.LIB").read_bytes())
    deck = choose(protected, auto_en)
    if (folder / "startup.cir").read_text("ascii") not in (deck, print_nodes(deck), render(deck)):
        raise ValueError("STEP_BENCH_DRIFT")
    return {
        "origin": "EXTERNAL_UNVERIFIED",
        "productionReady": False,
        "trace": read_trace(folder / "startup.out", step=True, delayed=protected, auto_en=auto_en),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--read", type=Path)
    mode.add_argument("--export", action="store_true")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--protected", action="store_true")
    profile.add_argument("--auto-en", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            inspect(args.read, args.protected, args.auto_en)
            if args.read
            else export(args.protected, args.auto_en)
            if args.export
            else run(step=True, protected=args.protected, auto_en=args.auto_en),
            indent=2,
        )
    )
