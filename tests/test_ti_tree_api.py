import pytest
from fastapi.testclient import TestClient

from apps.api.src import main
from packages.healing import ti
from packages.planner.tree import solve
from packages.simulation.protected import CASCADE, DEFAULT


def test_tree_repair(monkeypatch):
    calls = []

    forced = []

    def run(topology, pf, *, force=False):
        if force:
            forced.append(pf)
        calls.append((topology, pf))
        return {"passed": pf == 2200, "simulation": "COMPLETED", "errors": ["v5"] if pf != 2200 else []}

    monkeypatch.setattr(ti, "run_tree", run)
    c = TestClient(main.app)
    headers = {"origin": "http://testserver", "x-pt-token": main.token, "idempotency-key": "ti-tree"}
    data = {
        "fields": DEFAULT,
        "candidate": "parallel",
        "lock": "auto",
        "revision": solve(DEFAULT)["revision"],
    }

    def post(path, **extra):
        return c.post("/api/v1/tree/" + path, headers=headers, json=data | extra)

    assert post("ti-tree", revision="old").status_code == 409
    r = post("ti-tree").json()
    assert calls == [("parallel", 3300), ("parallel", 2200)]
    assert not r["productionReady"] and r["draft"]["bomCsv"].count(",C2991172,") == 2
    monkeypatch.setattr(main, "export_native", lambda req, opts: main.JSONResponse(opts))
    assert post("native", ticket=r["draft"]["ticket"]).json()["joint_group"] == "ti_2200"
    calls.clear()
    strict = post("ti-tree", margin55=True, force=True).json()
    assert forced == [2200]
    assert c.get("/api/v1/tree/ti-progress").json() == {"active": None}
    assert calls == [("parallel", 2200)]
    skipped, confirmed = strict["trials"]
    assert skipped["minPM"] < 55 <= confirmed["minPM"]
    assert skipped["result"]["reason"] == "PHASE_MARGIN"
    assert skipped["result"]["simulation"] == "NOT_RUN"
    assert strict["draft"]["selection"]["eachPF"] == 2200
    assert post("native", ticket=strict["draft"]["ticket"]).json()["joint_group"] == "ti_2200"


def test_tree_blocks_invalid_review(monkeypatch):
    with pytest.raises(ValueError, match="REFERENCE"):
        ti.tune(DEFAULT | {"ldoMA": "100"}, "parallel", tree=True)
    monkeypatch.setattr(
        ti, "run_tree", lambda *a: {"passed": False, "simulation": "COMPLETED", "errors": ["ENABLE"]}
    )
    sheet, trials = ti.tune(CASCADE, "cascade", tree=True)
    assert not sheet and len(trials) == 1
    monkeypatch.setattr(ti, "FIXED_BOM", "other")
    with pytest.raises(ValueError, match="BOM_DRIFT"):
        ti.tune(DEFAULT, "parallel", tree=True)
