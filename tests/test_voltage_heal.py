import shutil

import pytest
from fastapi.testclient import TestClient

from apps.api.src.main import app, token
from packages.circuit_ir.native_design import plan
from packages.healing.voltage import optimize

SIM = shutil.which("ngspice_con") or shutil.which("ngspice")


@pytest.mark.skipif(not SIM, reason="ngspice unavailable")
@pytest.mark.parametrize(
    ("vo", "ma", "status", "value"),
    [
        ("3.3", "600", "MODEL_PASS", "470"),
        ("1.8", "800", "BLOCKED", None),
        ("3.3", "200", "BASELINE_PASS", "39"),
        ("5", "800", "MODEL_PASS", "1000"),
    ],
)
def test_voltage_sweep(vo, ma, status, value):
    result = optimize({"output_v": vo, "load_ma": ma})
    assert result["selectedPF"] == value and result["status"] == status
    assert not result["productionReady"]
    for t in result["trials"]:
        assert len(t["corners"]) == 3
        assert t["passed"] == all(x["passed"] for x in t["corners"])
    if value:
        parts = plan(output_v=vo, load_ma=ma, cff_pf=value)["parts"]
        assert [p["code"] for p in parts if p["ref"] in ("C4", "C6")] == [
            result["trials"][-1]["code"]
        ] * 2
    else:
        assert len(result["trials"]) == 4


def test_reject_unverified_tuning(monkeypatch):
    client = TestClient(app)
    fields = {"min_v": "9", "max_v": "16", "output_v": "3.3", "load_ma": "600"}
    headers = {"origin": "http://testserver", "x-pt-token": token, "idempotency-key": "case"}

    def post(path, **kw):
        return client.post("/api/v1/tree/" + path, json=fields | kw, headers=headers)

    rev = post("select").json()["revision"]
    monkeypatch.setattr("apps.api.src.main.run_tune", lambda _: {"selectedPF": None})
    ticket = post("tune").json()["trial"]
    assert post("buck-native", revision=rev, trial=ticket).status_code == 409
    monkeypatch.setattr("apps.api.src.main.run_tune", lambda _: {"selectedPF": "470"})
    assert post("buck-native", revision=rev, trial=ticket).status_code == 409
    assert post("buck-native", revision=rev, cff_pf="1000").status_code == 422
    assert post("buck-native", revision=rev, output_v="4.2").status_code == 409
    with pytest.raises(ValueError):
        plan(output_v="3.3", cff_pf="123")
