import json
from pathlib import Path

import pytest

from packages.simulation import efuse as e


def test_input():
    data = json.loads(Path("docs/milestones/M5/input-limit.json").read_text())
    assert data.pop("screen") and data == e.design()
    assert 1.09 < data["nominalLimitA"] < 1.24
    assert e.PINS["PAD"] == "0" and e.PINS["5"] == "vin"
    with pytest.raises(ValueError):
        e.stage(19)


def test_coupling(monkeypatch):
    def simulate(net, measures, timeout):
        assert "Bdraw vin 0" in net and "L1 ls ln" in net and "Vsense sw1 ls" in net
        assert "315.221952u" in net and " @cout[i]" not in net and ".tran 60n 9m" in net
        assert "2m 0 7m 1" in net and "Vsrc raw" in net and "Bpass raw vin" in net
        m = {k: 0 for k in measures}
        for node, v in e.TARGETS.items():
            for suffix in ("min", "max", "end"):
                m[node + suffix] = v
        return m | {"srcmin": -2.1, "enabled": 12, "v5min": 4.7}

    monkeypatch.setattr(e, "_simulate", simulate)
    r = e.run(12)
    assert not r["passed"] and r["errors"] == ["v5", "INPUT_OR_CURRENT"]
