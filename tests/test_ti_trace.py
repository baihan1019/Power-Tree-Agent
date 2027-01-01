import pytest

from packages.simulation import ti_native as native
from packages.simulation import ti_trace as t


@pytest.mark.parametrize(
    "line",
    [
        "0 0 0 0 0\n1e-7 0 0 0 0",
        "0 0 nan 0 0",
        "0 0 0 0 0\nERROR(ORPSIM-1)",
        "0 0 0 0 0",
        "0 0 0 0 0\n0 0 0 0 0",
    ],
)
def test_refuse_partial(tmp_path, line):
    path = tmp_path / "out"
    path.write_text("TIME V(out) V(v33) V(v12) I(L2)\n" + line + "\nJOB CONCLUDED\n")
    with pytest.raises(ValueError):
        t.rails(path)


def test_voltage_and_peak_limits(monkeypatch):
    monkeypatch.setattr(
        t,
        "rows",
        lambda *args: iter(
            [
                (0, 0, 0, 0, 0),
                (0.013, 5, 3.3, 12, 0.3),
                (0.014, 4.759, 3.3, 12, 0.451),
                (0.016, 5, 3.3, 12, 0.2),
            ]
        ),
    )
    assert t.rails(None)["errors"] == ["v5", "L2_PEAK"]
    monkeypatch.setattr(
        t,
        "rows",
        lambda *args: iter([(0, 0, 0, 0, 0), (0.006, 1, -0.8, 12, 1.22), (0.016, 1, -0.2, 12, 2)]),
    )
    assert not t.supply(None)["errors"]


def test_both_required(monkeypatch, tmp_path):
    monkeypatch.setenv("PT_HOME", str(tmp_path))

    class Passthrough:
        single = False
        sources = ("rails", "supply")
        identity = "test"
        status = "MISS"

        def stage(self, profile, execute):
            return execute()

    monkeypatch.setattr(native.ti_cache, "Cache", lambda *args: Passthrough())
    monkeypatch.setattr(native.pspice, "find_cli", lambda: "pspice.exe")

    def solver(exe, topology, pf, profile):
        if profile == "supply":
            raise ValueError("PSPICE_CONVERGENCE")
        return {"errors": [], "origin": "LIVE"}

    monkeypatch.setattr(native, "solve", solver)
    r = native.run_tree("parallel", 3300)
    assert not r["passed"] and r["failedProfile"] == "supply" and r["passes"]["rails"]
    with pytest.raises(ValueError, match="PAIR_DRIFT"):
        native.combine({"appliedLibraries": {"model": "a"}}, {"appliedLibraries": {"model": "b"}})
