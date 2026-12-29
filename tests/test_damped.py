from decimal import Decimal

import pytest

from packages.simulation import joint, recipes, robust, startup


def test_damped_corners():
    d = joint._deck(joint.DEFAULT, False, 16, 3300, "4.7")
    low = robust._stress(d, -1, 3300, "4.7")
    for text in (
        "103.6526k",
        "6270.00p",
        "lx 17.6u",
        "lx sw .36",
        "Rsn sw ns 21.78",
        "Csn nx 0 950.00p",
        "i(Lsn)",
    ):
        assert text in low
    assert "Rsn sw ns 22" in startup.cold_deck(joint.DEFAULT, False, 12, 3300, "4.7")
    check = recipes.recheck(joint.DEFAULT, False)
    assert Decimal(check["staticEnvelope"][1]) < Decimal("5.15")
    assert len(check["boostByUH"]) == 3
    with pytest.raises(ValueError):
        recipes.recheck(joint.DEFAULT | {"boostMA": "200"}, False)


def test_snubber_power(monkeypatch):
    def fake(deck, measures):
        assert "snrms" in measures
        return {k: 1 for k in measures}

    monkeypatch.setattr(joint, "_simulate", fake)
    assert "SNUBBER_POWER" in joint.corner(joint.DEFAULT, False, 12, 3300, "4.7")["errors"]
