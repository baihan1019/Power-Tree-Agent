import pytest

from packages.simulation import pspice as p


def test_trace(tmp_path):
    output = tmp_path / "startup.out"
    with output.open("w") as f:
        f.write(" TIME  V(out) V(sw) I(L1)\n")
        for i in range(80001):
            f.write(f"{i * 1e-7:.8E} {min(5, i / 10000)} {12 if i % 20 < 8 else 0} .8\n")
    assert p.read_trace(output)["passed"]
    with output.open("a") as f:
        f.write("ERROR(ORPSIM-1)\n")
    with pytest.raises(ValueError, match="PSPICE_ERROR"):
        p.read_trace(output)
    output.write_text("TIME V(out) V(sw) I(L1)\n0 0 0 0\n")
    with pytest.raises(ValueError, match="INCOMPLETE"):
        p.read_trace(output)


def test_missing_backend(monkeypatch):
    monkeypatch.setattr(p, "library", lambda: b"fixture")
    monkeypatch.setattr(p, "verify", lambda x: {"simulation": "NOT_RUN"})
    monkeypatch.setattr(p, "find_cli", lambda: None)
    assert p.run()["simulation"] == "NOT_RUN"
    assert all(x in p.BENCH for x in ["188u", "6600p", "103.74k", ".PRINT TRAN"])


def test_external_cases(tmp_path, monkeypatch):
    from packages.simulation import native_cases as n

    monkeypatch.setattr(n, "verify", lambda data: {})
    (tmp_path / "TPS54202_TRANS.LIB").write_bytes(b"fixture")
    monkeypatch.setattr(n, "read_trace", lambda path: {"passed": True})
    assert len(set(n.cases().values())) == 4
    for key, deck in n.cases().items():
        assert "NUMDGT=8" in deck
        (tmp_path / (key + ".cir")).write_text(deck, encoding="ascii")
    assert n.read_results(tmp_path)["origin"] == "EXTERNAL_UNVERIFIED"
    (tmp_path / "low.cir").write_text("changed")
    with pytest.raises(ValueError, match="BENCH_DRIFT"):
        n.read_results(tmp_path)
