import pytest

from packages.circuit_ir.native_design import plan
from packages.simulation import joint, robust, startup


def test_bank():
    sheet = plan(ldo_ma="120", boost_ma="20", topology="parallel", joint_group="buffered")
    assert plan(**sheet["request"]) == sheet
    c = sheet["calculation"]["candidates"][0]
    assert len(c["bom"]) == 26
    for ref in ("C2", "C5", "C13", "C14"):
        assert c["buckRecheck"]["parts"][ref] == "C53084530"
        assert sheet["pins"][ref + ".1"] == "VOUT" and sheet["pins"][ref + ".2"] == "GND"
    args = (joint.DEFAULT, False, 16, 3300, "4.7")
    deck = joint._deck(*args, bank=True)
    assert "Cout v5 0 88u" in startup.cold_deck(*args, bank=True)
    assert "Cout nCout 0 70.4u" in robust._stress(deck, -1, 3300, "4.7")
    assert "Cout v5 0 44u" in joint._deck(*args)
    with pytest.raises(ValueError):
        joint.study(joint.DEFAULT, "parallel", 2200, "4.7", bank=True)


def test_refine(monkeypatch):
    calls = []

    def measure(deck, vin, *, fine):
        calls.append((deck, fine))
        if len(calls) == 1:
            raise RuntimeError("CHIP_NONCONVERGENCE")
        return {"errors": []}

    monkeypatch.setattr(robust, "_measure", measure)
    reviews = robust.refine("reltol=.005", 16, -1)
    assert len(reviews) == 2
    assert calls == [
        ("reltol=.003", False),
        ("reltol=.003 itl4=100 gmin=1e-10", False),
        ("reltol=.0025", True),
    ]
    monkeypatch.setattr(robust, "_measure", lambda *a, **kw: {"errors": ["v5"]})
    assert len(robust.refine("reltol=.005", 16, -1)) == 1
    with pytest.raises(ValueError):
        robust.refine("changed", 16, -1)
