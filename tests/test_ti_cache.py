"""A synthetic solver boundary is used only inside a disposable test home."""

import json

import pytest

from packages.simulation import ti_cache as cache
from packages.simulation import ti_native as native


@pytest.fixture
def rig(monkeypatch, tmp_path):
    exe = tmp_path / "engine.exe"
    exe.write_bytes(b"test")
    monkeypatch.setenv("PT_HOME", str(tmp_path))
    monkeypatch.setattr(native.pspice, "find_cli", lambda: str(exe))
    monkeypatch.setattr(cache, "prepare", lambda d: (d / "IC.lib").write_bytes(b"model"))
    calls = []

    def solve(path, t, pf, profile):
        assert native.progress()["phase"] == profile
        calls.append((pf, profile))
        source = native.deck(t, pf, profile)
        payload = (
            {"rails": {}, "peakL2A": 0.4}
            if profile == "rails"
            else {"peakL1A": 1, "inputPeakA": 1, "enCrossingMS": 6}
        )
        return dict(
            **payload,
            samples=320002,
            errors=[],
            appliedLibraries={"IC.lib": cache.digest(b"model")},
            netlistSHA256=cache.digest(source.encode()),
            circuitSHA256=cache.digest(source.split(".PRINT")[0].encode()),
            outputSHA256="0" * 64,
        )

    monkeypatch.setattr(native, "solve", solve)
    return exe, calls, solve


def test_repeat_force_and_drift(rig):
    exe, calls, _ = rig
    first = native.run_tree("parallel", 3300)
    assert first["origin"] == "LIVE" and native.progress() is None
    assert native.run_tree("parallel", 3300)["origin"] == "CACHE" and len(calls) == 2
    assert native.run_tree("parallel", 3300, force=True)["origin"] == "LIVE" and len(calls) == 4
    for t, pf in (("cascade", 3300), ("parallel", 2200)):
        assert native.run_tree(t, pf)["cacheKey"] != first["cacheKey"]
    exe.write_bytes(b"new version")
    assert native.run_tree("parallel", 3300)["origin"] == "LIVE"


def test_only_missing_pass_is_retried(rig, monkeypatch):
    _, calls, solve = rig

    def interrupted(*args):
        if args[-1] == "supply":
            raise ValueError("PSPICE_EXIT")
        return solve(*args)

    monkeypatch.setattr(native, "solve", interrupted)
    failed = native.run_tree("parallel", 3300)
    assert failed["simulation"] == "FAILED" and not failed["passed"]
    monkeypatch.setattr(native, "solve", solve)
    r = native.run_tree("parallel", 3300)
    assert r["origin"] == "RESUMED" and r["passed"]
    assert calls == [(3300, "rails"), (3300, "supply")]
    assert r["passes"]["rails"]["origin"] == "CACHE"


def test_library_and_analyzer_drift(rig, monkeypatch, tmp_path):
    first = native.run_tree("parallel", 3300)
    monkeypatch.setattr(cache, "prepare", lambda d: (d / "IC.lib").write_bytes(b"changed"))
    assert native.run_tree("parallel", 3300)["reason"] == "TI_CACHE_DRIFT"
    monkeypatch.setattr(cache, "prepare", lambda d: (d / "IC.lib").write_bytes(b"model"))
    other = tmp_path / "changed.py"
    other.write_text("# other rules")
    monkeypatch.setattr(cache.ti_trace, "__file__", str(other))
    assert native.run_tree("parallel", 3300)["cacheKey"] != first["cacheKey"]


def test_tamper_and_busy(rig):
    r = native.run_tree("parallel", 3300)
    path = cache.root() / (r["cacheKey"] + ".json")
    doc = json.loads(path.read_bytes())
    doc["payload"]["entries"]["rails"]["metrics"]["peakL2A"] = 0.01
    path.write_text(json.dumps(doc))
    r = native.run_tree("parallel", 3300)
    assert r["origin"] == "LIVE" and r["cacheState"] == "INVALID" and r["peakL2A"] == 0.4
    with cache.exclusive():
        assert native.run_tree("parallel", 3300)["reason"] == "TI_ENGINE_BUSY"
