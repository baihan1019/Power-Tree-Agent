from packages.circuit_ir.native_design import plan
from packages.healing import joint as healing
from packages.simulation import joint, robust, startup


def test_capacity_and_bindings():
    args = (joint.DEFAULT, False, 16, 3300, "4.7")
    deck = joint._deck(*args, bank="wide")
    assert "Cout v5 0 211u" in startup.cold_deck(*args, bank="wide")
    assert "Cout nCout 0 95.770457u" in robust._stress(deck, -1, 3300, "4.7")
    sheet = plan(ldo_ma="120", boost_ma="20", topology="parallel", joint_group="wide")
    assert sheet == plan(**sheet["request"])
    c = sheet["calculation"]["candidates"][0]
    for ref in ("C2", "C5", "C13", "C14"):
        assert sheet["changedValues"][ref] == "47uF"
        assert c["buckRecheck"]["parts"][ref] == "C2932477"
        assert sheet["pins"][ref + ".1"] == "VOUT"


def test_reject_thin_margin(monkeypatch):
    def result(*args, **kw):
        return {"passed": True, "corners": [{"metrics": {"v5low": 4.82, "v5high": 5.1}}]}

    def check(*args):
        return {
            "passed": True,
            "corners": [
                {"vin": vin, "side": s, "errors": [], "metrics": {"v5low": 4.759, "v5high": 5.1}}
                for vin in ("9", "16")
                for s in (0, 1, -1)
            ],
        }

    monkeypatch.setattr(healing, "study", result)
    monkeypatch.setattr(healing, "check", check)
    report = healing.optimize(joint.DEFAULT, "parallel")
    assert report["selected"] is None and report["trials"][0]["stressMarginMV"] == 9
