from packages.simulation.step_bench import protected_circuit, read_trace


def test_enable_window(tmp_path):
    net = protected_circuit()
    for line in ("2m 0 2.001m 3.3", "R10 mid fb 66500", "R3 mid fb 4020", "C6 out fb 3300p", "50n 10m"):
        assert line in net
    path = tmp_path / "startup.out"
    with path.open("w") as f:
        f.write("TIME V(OUT) V(SW) I(L1)\n")
        for i in range(100001):
            t = f"{i * 1e-7:.9E}".replace("E", "D")
            f.write(f"{t} {min(5, max(0, (i - 20000) / 10000))} {12 * (i % 2)} .8\n")
    r = read_trace(path, step=True, delayed=True)
    assert r["passed"] and r["minAfter8msV"] == 5 and r["preEnablePeakV"] == 0
    path.write_text(path.read_text().replace("1.000000000D-03 0 ", "1.000000000D-03 1 "))
    assert not read_trace(path, step=True, delayed=True)["passed"]
