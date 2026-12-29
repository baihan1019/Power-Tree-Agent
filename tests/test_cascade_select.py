import json
from pathlib import Path

import pytest

from packages.simulation.compensate import transient_deck
from packages.simulation.protected import CASCADE, DEFAULT, select_design


def test_cascade():
    with pytest.raises(ValueError, match="PROTECTED_RANGE"):
        select_design(DEFAULT, "cascade")
    r = select_design(CASCADE, "cascade")
    assert r["autoEnable"]["earliestMS"] > 2
    assert r["proposal"]["minPM"] >= 50
    net = transient_deck(r["proposal"], 16, -1, fields=CASCADE, series=True)
    assert "X3 v33 fb sw v33" in net and "L2 v33 lx" in net and "C9 v33" in net
    evidence = json.loads(Path("docs/milestones/M5/cascade-warm.json").read_bytes())
    assert evidence["topology"] == "cascade" and evidence["fields"] == CASCADE
    assert evidence["transientPassed"] and len(evidence["runs"]) == 4 and len(evidence["refined"]) == 2
    assert evidence["proposal"]["eachCode"] == r["proposal"]["eachCode"]
