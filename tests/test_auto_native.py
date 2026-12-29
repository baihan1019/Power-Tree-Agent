import pytest

from packages.simulation.step_bench import auto_circuit, read_trace


def test_auto_native(tmp_path):
    deck = auto_circuit()
    assert "Ven en" not in deck and "R11 vin en 100k" in deck and "C21 en 0 330n" in deck
    assert "16m 0 50n" in deck and "I(L1) V(en)" in deck
    p = tmp_path / "startup.out"
    with p.open("w") as f:
        f.write("TIME V(out) V(sw) I(L1) V(en)\n")
        for i in range(160001):
            v = min(5, max(0, (i - 58000) / 10000))
            f.write(f"{i * 1e-7:.9E} {v} {12 * (i % 2)} .8 {0 if i < 58000 else 1.8}\n")
    report = read_trace(p, step=True, auto_en=True)
    assert report["passed"] and report["minAfter14msV"] == 5
    assert report["enCrossingS"] == pytest.approx(0.0058)
    p.write_text(p.read_text().replace(".8 1.8\n", ".8 6\n", 1))
    with pytest.raises(ValueError, match="EN_RANGE"):
        read_trace(p, step=True, auto_en=True)
