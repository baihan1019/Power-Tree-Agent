from copy import deepcopy

import pytest

from packages.circuit_ir.symbols import POSITIONS, load_symbols, place
from packages.components.service import run


@pytest.fixture(scope="module")
def sample():
    return run(revised=True)[1]


def test_projection(sample):
    layout = place(sample, load_symbols())
    assert len(layout["parts"]) == 11
    pins = {p["endpoint"]: p for item in layout["parts"] for p in item["pins"]}
    assert len(pins) == 26 and len({(p["x"], p["y"]) for p in pins.values()}) == 26
    assert pins["U1.5"]["net"] == "NC" and pins["U1.5"]["endX"] is None
    assert pins["U1.4"]["net"] == "N_BUCK_FB"
    assert pins["C4.2"]["x"] - pins["C4.1"]["x"] == 30
    assert all(p["x"] % 5 == 0 and p["y"] % 5 == 0 for p in pins.values())


@pytest.mark.parametrize(
    "field,value", [("pinName", "wrong"), ("pinNumber", "5"), ("x", -19), ("side", "right")]
)
def test_wrong_pin(sample, field, value):
    rows = deepcopy(load_symbols())
    rows[0]["geometry"]["pins"][0][field] = value
    with pytest.raises(ValueError):
        place(sample, rows)


def test_symbols_missing(sample):
    with pytest.raises(ValueError):
        place(sample, load_symbols()[:-1])


def test_overlap(sample):
    with pytest.raises(ValueError, match="OVERLAP"):
        place(sample, load_symbols(), POSITIONS | {"R2": POSITIONS["R1"]})


def test_edge(sample):
    with pytest.raises(ValueError, match="BOUNDS"):
        place(sample, load_symbols(), POSITIONS | {"C1": (0, 0)})
