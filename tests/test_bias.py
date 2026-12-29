from decimal import Decimal as D

import pytest

from packages.simulation.bias import effective, summary


def test_manufacturer_curve():
    assert effective(0) == 188
    assert effective(5) == D("110.585282")
    assert effective("5.11605") > effective("5.2") > effective("5.2344")
    assert [c["effectiveUF"] for c in summary()["cases"]] == [95.770457, 110.585282, 126.438678]
    for x in ("-1", "6", "NaN"):
        with pytest.raises(ValueError):
            effective(x)
