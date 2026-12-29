import json
from pathlib import Path

import pytest

from packages.simulation import efuse
from packages.simulation.enable import timing


def test_rc_envelope():
    rows = json.loads(Path("docs/milestones/M5/auto-en.json").read_bytes())["cases"]
    assert len(rows) == 9
    for r in rows:
        calc = timing(r["vin"], r["side"])
        assert calc["passed"] and r["passed"] and r["deltaMS"] < 0.05
        assert calc["enableMS"] == pytest.approx(r["enableMS"])
        assert calc["enableMS"] > calc["readyMS"] and calc["peakV"] < 5.5
    with pytest.raises(ValueError):
        timing(17)


def test_network_drives_start(monkeypatch):
    def fake(net, measures, timeout):
        assert "R11 vin en 100k" in net and "C21 en 0 330n" in net
        assert "Bss 0 soft" in net and "Vss ss" not in net
        assert "X3 v33 fb sw v33" in net
        return {k: 0 for k in measures}

    monkeypatch.setattr(efuse, "_simulate", fake)
    r = efuse.run(
        12,
        design_case={
            "proposal": efuse.optimize()["proposal"],
            "fields": efuse.DEFAULT,
            "topology": "cascade",
        },
    )
    assert "ENABLE" in r["errors"]
