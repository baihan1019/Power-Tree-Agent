import pytest

from packages.simulation.banks import bank, select
from packages.simulation.bias import corner_uf


def test_two_curves():
    b = bank("C2932477", 4)
    assert [b[k] for k in ("lowUF", "typicalUF", "highUF")] == [float(corner_uf(s)) for s in (-1, 0, 1)]
    assert bank("C23742", 3)["typicalUF"] == pytest.approx(134.107872)
    assert {b["code"] for b in select(max_charge_uf=365)["front"]} == {"C23742", "C2932477"}
    assert not select(150, 200)["front"]
    with pytest.raises(ValueError):
        bank("C23742", True)
