from decimal import Decimal as D
from decimal import localcontext

import pytest

from packages.engineering.buck import CTX
from packages.planner.tree import (
    DEFAULT,
    affected,
    apply_result,
    boost,
    check_proposal,
    ldo,
    parse,
    solve,
    validate,
)


def test_import():
    text = "输入 9-16V，5V 800mA，3.3V 120mA，12V 20mA"
    assert parse(text) == DEFAULT
    assert solve(parse(text)) == solve(DEFAULT)
    with pytest.raises(ValueError):
        parse(text + "; delete")
    with pytest.raises(ValueError):
        parse(text.replace("20mA", "20W"))


def test_tb3():
    assert ldo(D("4.3"), D("4.3"), D(".25"), 70)["loadLossW"] == "0.25"
    assert not ldo(D(5), D(5), D(".12"), 50)["errors"]
    assert "DROPOUT" in ldo(D("3.4"), D("3.4"), D(".12"), 50)["errors"]
    assert "THERMAL" in ldo(D(5), D(5), D(".5"), 100)["errors"]


def test_tb4():
    assert boost(D("1.8"), D(6), D(18), D(".01"))["mode"] == "PFM"
    assert "CURRENT_LIMIT" in boost(D(5), D(5), D(12), D(".3"))["errors"]


def test_tb5():
    report = solve(DEFAULT)
    tree = next(c for c in report["candidates"] if c["id"] == "parallel")
    with localcontext(CTX):
        assert D(tree["busA"]) == D("0.8") + D(tree["ldo"]["inputA"]) + D(tree["boost"]["inputA"])
    assert tree["canWrite"] is False
    assert len(tree["bom"]) == 22
    assert tree["buckRecheck"]["initialRejection"] == "NO_CANDIDATE_L"
    assert tree["buckRecheck"]["parts"]["L1"] == "C329892"
    assert tree["buckRecheck"]["electrical"] == "UNKNOWN"
    assert tree["iterations"][-1]["status"] == "DRAFT"
    assert tree["nets"]["source"] != tree["nets"]["boost"]
    assert "boost_FB" in tree["netlist"] and "buck_FB" in tree["netlist"]
    assert "D1.1" in tree["netlist"]["rail_12"]
    assert "D1.2" in tree["netlist"]["boost_SW"]


@pytest.mark.parametrize(
    "edges",
    [
        [("source", "buck"), ("buck", "source")],
        [("source", "buck"), ("source", "load"), ("buck", "load")],
        [("source", "buck")],
        [("source", "buck"), ("buck", "bogus")],
    ],
)
def test_bad_graph(edges):
    with pytest.raises(ValueError):
        validate({"source", "buck", "load"}, edges)


def test_tb6():
    for kind in ["BOOST", "BUCK"]:
        with pytest.raises(ValueError):
            check_proposal({"topology": kind, "targetV": "12"}, DEFAULT)
    with pytest.raises(ValueError):
        check_proposal({"tool": "write"}, DEFAULT)


def test_tb7():
    assert all("BUCK_CURRENT" in c["errors"] for c in solve(DEFAULT | {"directMA": "2100"})["candidates"])
    assert "bom" in affected("load") and "simulation" in affected("load")
    assert "simulation" not in affected("move")
    assert "electrical" not in affected("price")
    assert apply_result("new", "old", {}) is None


def test_pfm_load():
    x = boost(D(5), D(5), D(12), D(".02"))
    assert D(x["corners"][0]["estimatedMaxA"]) > D(".02")
    assert "PFM_LOAD" in boost(D(5), D(5), D(12), D(".10"))["errors"]


def test_schematic():
    from xml.etree.ElementTree import fromstring

    from packages.circuit_ir.schematic import draw

    for c in solve(DEFAULT)["candidates"]:
        root = fromstring(draw(c))
        assert len(root.findall(".//{http://www.w3.org/2000/svg}circle")) == 54
