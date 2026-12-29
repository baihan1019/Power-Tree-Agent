import pytest

from packages.simulation import robust as r


def test_network():
    low = r.stressed(9, -1)
    assert low.count(".581-v(bfb)") == 2
    assert "ln 37.6u" in low and "lx 8.0u" in low
    assert "RCout v5 eCout 10m" in low and "LCout eCout nCout 1n" in low
    assert "Cout nCout 0 35.2u" in low and "11.615k" in low
    high = r.stressed(16, 1)
    assert "4620.00p" in high and "0.611-v(bfb)" in high
    with pytest.raises(ValueError):
        r.stressed("9\n.end", 0)


def test_fail_closed(monkeypatch):
    def measure(deck, vin):
        if vin == 16:
            raise RuntimeError("CHIP_NONCONVERGENCE")
        return {"errors": []}

    monkeypatch.setattr(r, "_measure", measure)
    report = r.check()
    assert len(report["corners"]) == 6 and not report["passed"]
    assert report["corners"][-1]["errors"] == ["CHIP_NONCONVERGENCE"]
    monkeypatch.setattr(r, "_deck", lambda *args: "changed")
    with pytest.raises(ValueError, match="DECK_DRIFT"):
        r.stressed(9, 0)


def test_live_load_and_group(monkeypatch):
    decks = []

    def collect(deck, vin):
        decks.append(deck)
        return {"vin": str(vin), "errors": []}

    monkeypatch.setattr(r, "_measure", collect)
    result = r.check(r.DEFAULT | {"directMA": "750", "minV": "10"}, "parallel", "feedforward")
    assert result["passed"] and len(decks) == 6
    assert "310u 0.75 " in decks[0] and "1900.00p" in decks[1]
    assert "C8 nC8 0 0.8u" in decks[1]
    assert result["corners"][0]["vin"] == "10"
    with pytest.raises(ValueError):
        r.check(group="injected")
