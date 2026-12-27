import pytest

from packages.circuit_ir.candidate import compile_tb2
from packages.healing.recheck import audit, locate
from packages.simulation.transient import FAULTS, deck


@pytest.mark.parametrize("code", list(FAULTS))
def test_localize(code):
    c = compile_tb2()
    case = deck(c, 12, code)
    result = locate(c, 12, case)
    assert result["fault"] == code
    assert result["replacement"].startswith("C")
    with pytest.raises(ValueError, match="LOCKED"):
        locate(c, 12, case, [result["ref"]])
    with pytest.raises(ValueError):
        locate(c, 12, case.replace("Vin vin", "Vin wrong"))


def test_no_regressions():
    state = {k: {"inside": True} for k in ("full", "light", "return")}
    state.update({k: {"recoverMs": 0.4, "deviationV": 0.1} for k in ("rise", "fall")})
    report = audit(state, state | {"fall": {"recoverMs": None, "deviationV": 0.31}})
    assert report["introduced"] == ["fall_T", "fall_V"] and not report["deviceRelease"]
