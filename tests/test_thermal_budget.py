from decimal import Decimal as D
from decimal import localcontext

from packages.engineering.buck import CTX
from packages.planner.tree import DEFAULT, ldo, solve


def test_temperature_headroom_and_current_boundary():
    with localcontext(CTX):
        result = ldo(D("4.85"), D("5.15"), D(".12"), 50)
        assert D(result["junctionMarginC"]) == D(125) - D(result["junctionEstimateC"])
        limit = D(result["currentCeilingA"])
        assert D(".12") < limit < D(".5")
        for delta, overload in [(D(0), False), (D("0.000001"), True)]:
            case = ldo(D("4.85"), D("5.15"), limit + delta, 50)
            assert ("THERMAL" in case["errors"]) == overload


def test_current_rating_and_dropout():
    assert ldo(D(4), D(4), D(".2"), 0)["currentCeilingA"] == "0.5"
    assert ldo(D("3.4"), D(4), D(".1"), 25)["currentCeilingA"] is None
    assert ldo(D(5), D(5), D(".1"), 125)["currentCeilingA"] == "0"


def test_thermal_budget_accounts_for_downstream_load():
    rows = {c["id"]: c for c in solve(DEFAULT)["candidates"]}
    assert D(rows["parallel"]["ldo"]["junctionMarginC"]) > 0
    assert D(rows["cascade"]["ldo"]["junctionMarginC"]) < 0
    assert "THERMAL" in rows["cascade"]["errors"]
    assert not rows["parallel"]["ldo"]["thermalVerified"]
