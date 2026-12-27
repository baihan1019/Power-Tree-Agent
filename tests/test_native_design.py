import pytest

from packages.circuit_ir.native_design import plan
from packages.circuit_ir.tb2_sheet import validate


def test_cap_bank():
    single = plan()
    double = plan("10", "15", "1000", "35")
    assert len(single["parts"]) == 11 and len(double["parts"]) == 12
    assert double["pins"]["C12.1"] == "VIN" and double["pins"]["C12.2"] == "GND"
    assert double["calculation"]["busCeilingA"] == "1"
    assert double["parts"][-1]["code"] == "C53084530"
    double["parts"].pop()
    with pytest.raises(ValueError, match="PLAN_CHANGED"):
        validate(double, {})


@pytest.mark.parametrize(
    "args",
    [
        {"min_v": "17"},
        {"cin_uf": "45"},
        {"load_ma": "0"},
        {"load_ma": "1500"},
        {"max_v": "NaN"},
        {"min_v": "8"},
    ],
)
def test_no_project_on_invalid_input(args):
    with pytest.raises(ValueError):
        plan(**args)
