"""Re-evaluate the checked-in ngspice measurements without TI binaries."""

import json
from pathlib import Path

from packages.simulation.joint import TARGETS
from packages.simulation.recipes import GROUPS


def test_published_loop():
    root = Path("docs/milestones/M5")
    report = json.loads((root / "validated-loop.json").read_bytes())
    audit = json.loads((root / "buffered-audit.json").read_bytes())
    assert "ticket" not in report and not report["productionReady"]
    assert report["selected"] == audit["request"]["joint_group"] == "buffered"
    trials = report["trials"]
    assert [t["group"] for t in trials] == [g for g in GROUPS if g != "wide"]
    assert not trials[-3]["stress"]["passed"]
    assert trials[-2]["stress"]["reviews"][0]["errors"] == ["v5"]
    final = trials[-1]
    assert final["cold"]["passed"] and final["cold"]["coutUF"] == 88
    stress = final["stress"]
    assert stress["passed"] and len(stress["corners"]) == 6
    assert [p["settings"] for p in stress["reviews"]] == ["reltol=.003", "reltol=.0025"]
    assert stress["reviews"][-1]["stepNs"] == 25
    for case in final["corners"] + stress["corners"] + stress["reviews"]:
        m = case["metrics"]
        assert case["errors"] == [] and m["peak2"] <= 0.45 and m["peak1"] < 2.5
        assert m["snrms"] ** 2 * 22.22 <= 0.05
        for node, target in TARGETS.items():
            assert 0.95 * target <= m[node + "low"] <= m[node + "high"] <= 1.05 * target
            assert abs(m[node + "end"] - target) <= 0.03 * target
