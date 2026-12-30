import pytest

from packages.simulation import pspice as p


def test_ti_adapter(monkeypatch, tmp_path):
    engine = tmp_path / "pspice.exe"
    monkeypatch.setattr(p, "library", lambda: b"fixture")
    monkeypatch.setattr(p, "verify", lambda data: {"productionReady": False})
    monkeypatch.setattr(p, "find_cli", lambda: str(engine))

    def execute(args, root, startup):
        assert args == [str(engine), "/r", "/e", "startup.cir"]
        assert ".PRINT TRAN V([out]) V([sw]) I(L1) V([en])" in (root / "startup.cir").read_text()
        assert (root / "TPS54202_TRANS.LIB").read_bytes() == b"fixture"
        raise ValueError("PSPICE_CONVERGENCE")

    monkeypatch.setattr(p, "execute", execute)
    r = p.run(auto_en=True)
    assert not r["passed"] and r["reason"] == "PSPICE_CONVERGENCE"
    assert r["engine"] == "PSpice for TI" and r["simulation"] == "FAILED"


def test_zero_exit_without_job(tmp_path):
    import sys

    (tmp_path / "startup.out").write_text("TIME V(out) V(sw) I(L1)")
    with pytest.raises(ValueError, match="INCOMPLETE"):
        p.execute([sys.executable, "-c", "pass"], tmp_path, None)
