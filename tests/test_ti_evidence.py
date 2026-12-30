"""Check saved results for netlist drift. Evidence never authorizes new exports."""

import json
from pathlib import Path

import pytest

from packages.simulation.ti_native import LIBRARIES, combine, deck, sha


@pytest.mark.parametrize("topology", ["parallel", "cascade"])
def test_saved_study(topology):
    r = json.loads(Path(f"docs/milestones/M5/ti-tree-{topology}.json").read_text())
    assert r["libraries"] == LIBRARIES and r["topology"] == topology and not r["productionReady"]
    for profile in ("rails", "supply"):
        source = deck(topology, r["eachPF"], profile)
        p = r["passes"][profile]
        assert p["netlistSHA256"] == sha(source.encode("ascii"))
        assert p["circuitSHA256"] == sha(source.split(".PRINT")[0].encode("ascii"))
        assert p["samples"] >= 320001
    combined = combine(r["passes"]["rails"], r["passes"]["supply"])
    assert combined.items() <= r.items() and combined["passed"]
    assert r["peakL2A"] <= 0.45 and r["peakL1A"] < 2.5 and r["inputPeakA"] <= 2
    assert r["rails"]["v5"]["marginMV"] >= 10
