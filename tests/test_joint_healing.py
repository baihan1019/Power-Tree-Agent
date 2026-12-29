import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from apps.api.src.main import app, token
from packages.circuit_ir.native_design import plan
from packages.healing import joint
from packages.planner.tree import DEFAULT, solve


def sample(ok, lo=4.81, hi=5.2):
    return {"passed": ok, "corners": [{"metrics": {"v5low": lo, "v5high": hi}}]}


def test_search(monkeypatch):
    monkeypatch.setattr(joint, "study", lambda f, t, p, u: sample(p == 1000))
    result = joint.optimize(DEFAULT, "parallel")
    assert result["selected"] == "feedforward" and len(result["trials"]) == 2
    monkeypatch.setattr(joint, "study", lambda *a: sample(False))
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None


def test_upper_guard(monkeypatch):
    monkeypatch.setattr(joint, "study", lambda *args: sample(True, hi=5.22))
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None


def test_ticket_and_bom(monkeypatch):
    monkeypatch.setattr(
        joint, "study", lambda f, t, p, u: sample(u == "4.7", 4.767 if p == 1500 else 4.8)
    )
    client = TestClient(app)
    body = {
        "fields": DEFAULT,
        "lock": "auto",
        "revision": solve(DEFAULT)["revision"],
        "candidate": "parallel",
    }

    def post(path, **kw):
        return client.post(
            "/api/v1/tree/" + path,
            json=body | kw,
            headers={"origin": "http://testserver", "x-pt-token": token, "idempotency-key": "case"},
        )

    ticket = post("joint").json()["ticket"]
    monkeypatch.setattr("apps.api.src.main.export_native", lambda req, options: JSONResponse(options))
    assert post("native", ticket="bad").status_code == 409
    assert post("native", ticket=ticket, revision="other").status_code == 409
    assert post("native", joint_group="coupled").status_code == 422
    options = post("native", ticket=ticket).json()
    assert options["joint_group"] == "reserve"
    sheet = plan(**options)
    assert plan(**sheet["request"]) == sheet
    codes = {i["ref"]: i["code"] for i in sheet["parts"]}
    assert codes["C4"] == codes["C6"] == "C2991172" and codes["C8"] == "C19666"
    assert all(codes[i["ref"]] == i["code"] for i in sheet["calculation"]["candidates"][0]["bom"])
    with pytest.raises(ValueError):
        plan(**(options | {"joint_group": "custom"}))
