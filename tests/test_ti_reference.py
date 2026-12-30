import pytest

from packages.simulation.reference import compare, fingerprint, reference_deck


def test_pwm_isolation():
    deck = reference_deck(25)
    assert ".LIB" not in deck and "Xbuck" not in deck
    assert "C21 en 0 330n" in deck and "Cout out 0 143.655685u" in deck
    with pytest.raises(ValueError, match="STEP"):
        reference_deck(10)
    r = {"model": "PWM_SURROGATE", "benchSHA256": fingerprint()}
    with pytest.raises(ValueError, match="DRIFT"):
        compare(r, {})
    with pytest.raises(ValueError, match="INCOMPLETE"):
        compare(r, r)


def test_published_comparison():
    import hashlib
    import json
    from pathlib import Path

    from packages.simulation.official import SHA
    from packages.simulation.pspice import render
    from packages.simulation.step_bench import auto_circuit

    record = json.loads(Path("docs/milestones/M5/ti-rc-step.json").read_text())
    native = record["native"]
    assert native["sha256"] == SHA
    assert native["netlistSHA256"] == hashlib.sha256(render(auto_circuit()).encode("ascii")).hexdigest()
    assert native["samples"] >= 320001 and native["passed"] and not native["productionReady"]
    assert compare(record["reference"][0], native)["nativeMinusPWM"] == record["nativeMinusPWM"]
    assert not record["referenceWithin2mV"] and record["referenceMinDeltaMV"] > 2
