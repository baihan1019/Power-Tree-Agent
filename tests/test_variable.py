from decimal import Decimal as D

import pytest

from packages.circuit_ir.native_design import plan


@pytest.mark.parametrize("target", ["1.2", "1.8", "2.5", "3.3", "3.731", "4.2", "5", "6"])
def test_select(target):
    s = plan(output_v=target, load_ma="600")
    c = s["calculation"]
    assert not c["productionReady"]
    assert D(c["lowV"]) >= D(target) * D(".95") and D(c["highV"]) <= D(target) * D("1.05")
    assert next(i for i in s["parts"] if i["ref"] == "R2")["code"] == c["code"]
    assert s == plan(**s["request"])


@pytest.mark.parametrize("bad", ["0", "3V", "NaN", "16", "-2", "1.19", "6.01", "3\n.end"])
def test_reject(bad):
    with pytest.raises(ValueError):
        plan(output_v=bad)
