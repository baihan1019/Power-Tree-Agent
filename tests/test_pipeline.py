from copy import deepcopy

import pytest

from packages.circuit_ir.candidate import compile_tb2, verify
from packages.healing.candidates import repair
from packages.simulation.transient import deck, metrics


@pytest.fixture(scope="module")
def sample():
    return compile_tb2()


def test_roundtrip(sample):
    assert verify(sample) == 25
    assert len(sample["ir"]["instances"]) == 11
    assert not sample["canWrite"]
    assert len(sample["dsl"]["marks"]) == 29


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s["dsl"]["wires"].pop(),
        lambda s: s["dsl"]["wires"][0]["points"][0].update(x=11),
        lambda s: s["ir"]["instances"][0].update(refdes="bad"),
        lambda s: s.update(canWrite=True),
        lambda s: s["dsl"]["marks"][0].update(text="GND!"),
    ],
)
def test_tamper(sample, change):
    x = deepcopy(sample)
    change(x)
    with pytest.raises(ValueError):
        verify(x)


def test_deck(sample):
    net = deck(sample, 12)
    assert "XU1 0 n_buck_sw vin n_buck_fb en n_buck_boot" in net
    assert "R3 n_buck_fb_mid n_buck_fb" in net
    with pytest.raises(ValueError):
        deck(sample, "12\\n.include")


def test_bad_trace():
    with pytest.raises(ValueError):
        metrics([(0, 0), (1, 1)])


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("LOCKED", "LOCKED"),
        ("EMPTY", "NO_ALTERNATIVE"),
        ("DIVERGED", "MODEL_UNKNOWN"),
        ("CYCLE", "REPEATED"),
        ("LIMIT", "BUDGET"),
    ],
)
def test_stop(fault, reason):
    assert repair(fault)["stop"] == reason
