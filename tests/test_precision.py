from subprocess import TimeoutExpired

from packages.simulation import precision as p
from packages.simulation.chips import OPTIONS


def test_strict_retry(monkeypatch):
    calls = []

    def run(deck, vin, *, strict_step, timeout):
        calls.append(strict_step)
        assert "reltol=.001 " in deck and 0 < timeout <= 90
        if len(calls) == 1:
            raise TimeoutExpired("ngspice", timeout)
        return {"errors": [], "metrics": {"v5low": 4.765 if strict_step == 25 else 4.761, "v5high": 5.1}}

    monkeypatch.setattr(p, "_measure", run)
    result = p.strict(OPTIONS, 16, -1)
    assert calls == [25, 25, 12.5]
    assert result[0]["retries"][0]["reason"] == "TIMEOUT"
    assert result[1]["errors"] == ["V5_STEP_SENSITIVITY"]


def test_no_retry_on_electrical_failure(monkeypatch):
    monkeypatch.setattr(p, "_measure", lambda *a, **kw: {"errors": ["v5"]})
    assert len(p.strict(OPTIONS, 16, -1)) == 1


def test_bounded(monkeypatch):
    def fail(*a, **kw):
        raise RuntimeError("CHIP_NONCONVERGENCE")

    monkeypatch.setattr(p, "_measure", fail)
    r = p.strict(OPTIONS, 16, -1)
    assert r[0]["errors"] == ["CHIP_NONCONVERGENCE"] and len(r[0]["retries"]) == 3
