import json
from pathlib import Path

import pytest

from packages.simulation import ti_eight as eight
from packages.simulation import ti_native as native


def test_recorded_comparison():
    folder = Path("docs/milestones/M5")
    single = json.loads((folder / "ti-eight-parallel.json").read_bytes())
    dual = json.loads((folder / single["baseline"]).read_bytes())
    assert single["netlistSHA256"] == eight.NETLIST and single["librarySHA256"] == eight.HASHES
    assert (
        single["samplesPerTable"]
        == dual["passes"]["rails"]["samples"]
        == dual["passes"]["supply"]["samples"]
    )
    assert single["metrics"].items() <= dual.items()
    assert not single["productionReady"]


def test_pinned_profile():
    assert eight.source().count(".PRINT TRAN") == 2
    assert native.sha(eight.source().encode()) == eight.NETLIST
    assert not eight.available("pspice.exe", "cascade", 3300)
    assert not eight.available("pspice.exe", "parallel", 2200)
    assert set(eight.HASHES) == {
        n + s for n in ("TPS54202_TRANS.LIB", *eight.FILES.values()) for s in ("", "sig")
    }


def test_eight_cache_and_export(tmp_path, monkeypatch):
    from packages.adapters.lceda.draft import verify_tree_evidence
    from packages.circuit_ir.protected import digest, protected
    from packages.simulation.protected import DEFAULT

    exe = tmp_path / "test.exe"
    exe.write_bytes(b"test")
    monkeypatch.setenv("PT_HOME", str(tmp_path))
    monkeypatch.setattr(native.pspice, "find_cli", lambda: str(exe))
    monkeypatch.setattr(eight, "available", lambda *args: True)
    calls = []

    def solver(exe, t, pf, name):
        calls.append(name)
        return {
            "rails": {"rails": {}, "peakL2A": 0.4, "errors": []},
            "supply": {"peakL1A": 1, "inputPeakA": 1, "enCrossingMS": 6, "errors": []},
            "samples": 320002,
            "outputSHA256": "0" * 64,
            "appliedLibraries": eight.HASHES,
            "netlistSHA256": eight.NETLIST,
            "circuitSHA256": native.sha(eight.source().split(".PRINT")[0].encode()),
        }

    monkeypatch.setattr(native, "solve", solver)
    assert native.run_tree("parallel", 3300)["origin"] == "LIVE"
    r = native.run_tree("parallel", 3300)
    assert calls == ["eight"] and r["passed"] and r["origin"] == "CACHE"
    sheet = protected(DEFAULT, "parallel", 3300)
    trial = {
        "eachPF": 3300,
        "code": "C190576",
        "minPM": sheet["protection"]["proposal"]["minPM"],
        "requiredPM": 50,
        "result": r,
    }
    report = {
        "sheetDigest": digest(sheet),
        "topology": "parallel",
        "trials": [trial],
        "productionReady": False,
    }
    verify_tree_evidence(sheet, report)
    r["passes"]["supply"]["outputSHA256"] = "changed"
    with pytest.raises(RuntimeError, match="TI_EIGHT_BINDING"):
        verify_tree_evidence(sheet, report)


@pytest.mark.parametrize("bad", [b"ERROR(ORPSIM-1)", b"JOB CONCLUDED", b"TIME V(out)\nJOB CONCLUDED"])
def test_missing_channels(tmp_path, bad):
    output = tmp_path / "startup.out"
    output.write_bytes(bad)
    with pytest.raises(ValueError):
        eight.measure(output)
