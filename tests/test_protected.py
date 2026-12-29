from decimal import Decimal as D

import pytest

from packages.simulation.protected import DEFAULT, select_design
from packages.simulation.recipes import recheck


def test_trim_and_selection():
    with pytest.raises(ValueError, match="TRIM_TOLERANCE"):
        recheck(DEFAULT, False, D("4.02"))
    x = select_design()
    assert D(x["checked"]["staticEnvelope"][1]) < D("5.15")
    for ma, count, pf in [("800", 6, 3300), ("630", 5, 2200)]:
        p = select_design(DEFAULT | {"directMA": ma})["proposal"]
        assert p["bank"]["count"] == count and p["eachPF"] == pf
        assert p["minPM"] >= 50 and p["trimOhm"] == pytest.approx(4020 * 66500 / 70520)
    with pytest.raises(ValueError):
        select_design(DEFAULT | {"directMA": "850"})
