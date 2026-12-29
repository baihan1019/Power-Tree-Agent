import pytest

from packages.simulation import startup as s


def test_input_path():
    d = s.cold_deck(s.DEFAULT, False, 16, 3300, "4.7", bank="wide", ramp_us=250)
    for key in (
        "250u 16",
        "250u 0 5.25m 1",
        "Cin ci 0 26.4u",
        "Rcin vin ci 50m",
        "Cout v5 0 211u",
        "i(Vsrc) v(vin) @cout[i]",
    ):
        assert key in d
    with pytest.raises(ValueError):
        s.cold_deck(s.DEFAULT, False, 16, 3300, "4.7", bank="wide", ramp_us=1)


def test_input_limit(monkeypatch):
    def fake(deck, measures, **kw):
        row = {k: 0 for k in measures}
        for n, v in s.TARGETS.items():
            for key in ("max", "min", "final"):
                row[n + key] = v
        return dict(row, srcmin=-4, capmax=0.5, capcharge=0.001055)

    monkeypatch.setattr(s, "_simulate", fake)
    r = s.startup(s.DEFAULT, False, 16, 3300, "4.7", bank="wide")
    assert r["errors"] == ["INPUT_INRUSH"] and not r["passed"]


def test_envelope():
    from packages.simulation.inrush import screen

    r = screen()
    assert not r["passed"] and r["minLinearRampUs"] == 211.2
    assert [x["inputPeakA"] for x in r["cases"][-2:]] == [4.224, 1.6896]
    assert 0 < r["typicalMeanA"] < r["upperMeanA"]


def test_charge_profile():
    from packages.simulation.charge import trace

    a, b = trace()["profiles"]
    assert a["peakA"] > a["meanA"]
    assert b["samples"][-1]["chargeUC"] == 1055
    assert b["peakA"] == b["meanA"] == 0.211
