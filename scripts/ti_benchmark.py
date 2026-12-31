"""Offline profiling of existing raw outputs only. Never runs PSpice or seeds any cache."""

import argparse
import json
import re
from pathlib import Path
from time import perf_counter

from packages.simulation.ti_native import deck, measure


def benchmark(topology, profile, folder):
    expected = json.loads(Path(f"docs/milestones/M5/ti-tree-{topology}.json").read_bytes())
    start = perf_counter()
    source = deck(topology, expected["eachPF"], profile)
    built = perf_counter()
    if source != (folder / "startup.cir").read_text("ascii"):
        raise ValueError("TI_BENCH_DRIFT")
    r = measure(folder, profile, source)
    elapsed = perf_counter() - built
    if any(expected["passes"][profile][k] != v for k, v in r.items()):
        raise ValueError("TI_RESULT_DRIFT")
    job = re.search(rb"Total job time .*?=\s+([\d.]+)", (folder / "startup.out").read_bytes())
    return {
        "topology": topology,
        "profile": profile,
        "samples": r["samples"],
        "matching": True,
        "deckSeconds": built - start,
        "parseSeconds": elapsed,
        "priorSolverSeconds": float(job[1]) if job else None,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("topology", choices=("parallel", "cascade"))
    p.add_argument("profile", choices=("rails", "supply"))
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    print(json.dumps(benchmark(args.topology, args.profile, args.folder), indent=2))
