from decimal import Decimal as D

import pytest

from packages.planner.tree import DEFAULT, boost, ldo, parse, solve


@pytest.mark.parametrize("unit", ["MA", "Ma", "ma", "A", "uA", "mV"])
def test_no_unit_case_folding(unit):
    with pytest.raises(ValueError, match="REQUIREMENTS_FORMAT"):
        parse(f"输入 9-16V，5V 800{unit}，3.3V 120mA，12V 20mA")


@pytest.mark.parametrize("bad", ["-0.1", "NaN", "Infinity", "-Infinity"])
def test_reject_nonphysical_loads(bad):
    with pytest.raises(ValueError, match="LDO_DOMAIN"):
        ldo(D(5), D(5), D(bad), 50)
    with pytest.raises(ValueError, match="BOOST_DOMAIN"):
        boost(D(5), D(5), D(12), D(bad))


def test_reversed_or_invalid_voltage():
    with pytest.raises(ValueError, match="LDO_DOMAIN"):
        ldo(D(5), D(4), D(".1"), 50)
    with pytest.raises(ValueError, match="BOOST_DOMAIN"):
        boost(D("NaN"), D(5), D(12), D(".01"))


@pytest.mark.parametrize("v", ["5.01", "5.15"])
def test_buck_cannot_guarantee_entire_requested_envelope(v):
    candidate = solve(DEFAULT | {"minV": v}, "parallel")["candidates"][0]
    assert "BUCK_HEADROOM_UNVERIFIED" in candidate["warnings"]
    assert candidate["verdict"] != "PASS" and not candidate["canWrite"]
