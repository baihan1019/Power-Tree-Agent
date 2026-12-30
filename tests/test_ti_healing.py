import pytest
from fastapi.testclient import TestClient

from apps.api.src import main
from packages.circuit_ir.native_design import plan
from packages.healing import ti
from packages.planner.tree import DEFAULT, solve
from packages.simulation.step_bench import auto_circuit


def test_ti_correction(monkeypatch):
    seen = []

    def measure(*, auto_en, each_pf):
        assert auto_en
        seen.append(each_pf)
        return {
            "simulation": "COMPLETED",
            "passed": each_pf == 2200,
            "enCrossingS": 0.006,
            "preEnablePeakV": 0,
            "switchRangeV": [0, 12],
        }

    monkeypatch.setattr(ti, "run", measure)
    client = TestClient(main.app)
    headers = {"origin": "http://testserver", "x-pt-token": main.token, "idempotency-key": "ti"}
    payload = {
        "fields": DEFAULT,
        "lock": "auto",
        "revision": solve(DEFAULT)["revision"],
        "candidate": "parallel",
    }

    def post(path, **kwargs):
        return client.post("/api/v1/tree/" + path, json=payload | kwargs, headers=headers)

    assert post("ti", revision="stale").status_code == 409
    d = post("ti").json()["draft"]
    assert seen == [3300, 2200]
    assert d["bomCsv"].count(",C2991172,") == 2 and d["selection"]["eachPF"] == 2200
    monkeypatch.setattr(main, "export_native", lambda req, options: main.JSONResponse(options))
    options = post("native", ticket=d["ticket"]).json()
    assert options["joint_group"] == "ti_2200"
    sheet = plan(**options)
    assert sheet["changedValues"]["C4"] == sheet["changedValues"]["C6"] == "2.2nF"
    assert plan(**sheet["request"]) == sheet
    original = main.joint_results[d["ticket"]]
    monkeypatch.setitem(main.joint_results, d["ticket"], (*original[:2], "ti_1500", original[3]))
    assert post("native", ticket=d["ticket"]).status_code == 409


def test_ti_fail_closed(monkeypatch):
    monkeypatch.setattr(ti, "run", lambda **kw: {"simulation": "FAILED", "passed": False})
    draft, trials = ti.tune(DEFAULT, "parallel")
    assert draft is None and len(trials) == 1
    with pytest.raises(ValueError, match="TI_BENCH_RANGE"):
        ti.tune(DEFAULT | {"directMA": "630"}, "parallel")
    with pytest.raises(ValueError, match="TI_COMPENSATION"):
        auto_circuit("1500p\n.END")
    assert auto_circuit(1500).count("out fb 1500p") == 2


def test_cli_exit_codes(monkeypatch, capsys):
    import json

    original = ti.tune
    for sim, code in [("COMPLETED", 1), ("FAILED", 2)]:
        monkeypatch.setattr(
            ti, "tune", lambda fields, topology, status=sim: (None, [{"result": {"simulation": status}}])
        )
        assert ti.main(["--cascade"]) == code
        result = json.loads(capsys.readouterr().out)
        assert result["topology"] == "cascade" and "bomCsv" not in result
    monkeypatch.setattr(ti, "run", lambda **kw: {"simulation": "COMPLETED", "passed": True})
    monkeypatch.setattr(ti, "tune", original)
    assert ti.main([]) == 0
    assert "C190576" in json.loads(capsys.readouterr().out)["bomCsv"]
