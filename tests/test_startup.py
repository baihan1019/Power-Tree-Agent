import pytest

from packages.simulation import startup as s


def test_deck():
    for series in [False, True]:
        deck = s.cold_deck(s.DEFAULT, series, 12, 2200, "4.7")
        assert ".ic" not in deck and "100u 12" in deck and "5.1m 1" in deck
        assert deck.count("Rload") == 3 and ("X3 v33" if series else "X3 v5") in deck
        assert "4400p" in deck and "time<" not in deck


def test_screen(monkeypatch):
    with pytest.raises(ValueError):
        s.startup(s.DEFAULT, False, 17, 2200, "4.7")

    def fake(deck, measures, *, timeout):
        assert timeout == 360
        data = {k: 0 for k in measures}
        for node, v in s.TARGETS.items():
            for key in ["max", "min", "final"]:
                data[node + key] = v
        data.update(i2=0.46, outinitial=1, v5max=5.26, v33min=3)
        return data

    monkeypatch.setattr(s, "_simulate", fake)
    r = s.startup(s.DEFAULT, False, 12, 2200, "4.7")
    assert not r["passed"] and r["errors"] == ["v5", "v33", "out", "CURRENT"]
