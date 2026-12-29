import pytest

from packages.simulation.step_bench import circuit, read_trace


def test_dynamic(tmp_path):
    deck = circuit()
    assert "143.655685u" in deck and "104.02k" in deck and "7.01m 0" in deck
    p = tmp_path / "startup.out"
    with p.open("w") as f:
        f.write("TIME V(OUT) V(SW) I(L1)\n")
        for i in range(80001):
            v = 4.755 if i == 63000 else 5.1 if i == 71000 else min(i / 10000, 5)
            f.write(f"{i * 1e-7:.8E} {v} {12 * (i % 2)} .8\n")
    r = read_trace(p, step=True)
    assert (
        not r["passed"] and r["droopMV"] == pytest.approx(245) and r["overshootMV"] == pytest.approx(100)
    )
    p.write_text("TIME V(OUT) V(SW) I(L1)\n0 NaN 0 0\n")
    with pytest.raises(ValueError, match="TRACE"):
        read_trace(p, step=True)
