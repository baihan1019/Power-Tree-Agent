import cmath
import math

import pytest

from packages.simulation.loop import analyze, gain


def test_phase_and_gain():
    r = analyze()
    assert not r["productionReady"] and not r["passed"] and len(r["cases"]) == 6
    for c in r["cases"]:
        (u,) = c["unity"]
        (p,) = c["phase"]

        def value(freq, c=c):
            return gain(freq, c["side"], False, 0.3, c["delayCycles"])

        assert abs(value(u["hz"])) == pytest.approx(1, abs=0.001)
        assert u["pmDeg"] == pytest.approx(180 + math.degrees(cmath.phase(value(u["hz"]))), abs=0.01)
        assert abs(math.degrees(cmath.phase(value(p["hz"])))) == pytest.approx(180, abs=0.01)
        assert 38 < u["pmDeg"] < 45 and p["gmDB"] > 6 and not c["passed"]


def test_topology():
    assert gain(100, 0, True, 0.3, 0.5) == gain(100, 0, True, 0, 0.5)
    assert gain(100, 0, False, 0.3, 0.5) != gain(100, 0, False, 0, 0.5)
    with pytest.raises(ValueError):
        analyze(topology="auto")
