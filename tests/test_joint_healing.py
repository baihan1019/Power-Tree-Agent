import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from apps.api.src.main import app, token
from packages.circuit_ir.native_design import plan
from packages.healing import joint
from packages.planner.tree import DEFAULT, solve


def sample(ok, lo=4.81, hi=5.2):
    return {"passed": ok, "corners": [{"metrics": {"v5low": lo, "v5high": hi}}]}


def stress(*args):
    return {
        "passed": True,
        "corners": [
            {"vin": v, "side": s, "errors": [], "metrics": {"v5low": 4.8, "v5high": 5.05}}
            for v in ("9", "16")
            for s in (0, -1, 1)
        ],
    }


def test_gate(monkeypatch):
    monkeypatch.setattr(joint, "study", lambda *a, **kw: sample(True))
    monkeypatch.setattr(joint, "check", lambda *args: dict(stress(), corners=stress()["corners"][:-1]))
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None
    monkeypatch.setattr(joint, "check", lambda f, t, g: dict(stress(), passed=g == "damped"))
    monkeypatch.setattr(joint, "startup", lambda *a: {"passed": False})
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None
    monkeypatch.setattr(joint, "startup", lambda *a: {"passed": True})
    assert joint.optimize(DEFAULT, "parallel")["selected"] == "damped"


def test_buffered_fallback(monkeypatch):
    monkeypatch.setattr(joint, "study", lambda *a, **kw: sample(True))
    monkeypatch.setattr(joint, "check", lambda f, t, g: dict(stress(), passed=g == "buffered"))
    monkeypatch.setattr(joint, "startup", lambda *a, **kw: {"passed": kw.get("bank", False)})
    assert joint.optimize(DEFAULT, "parallel")["selected"] == "buffered"


def test_search(monkeypatch):
    monkeypatch.setattr(joint, "check", stress)
    monkeypatch.setattr(joint, "study", lambda f, t, p, u, **kw: sample(p == 1000))
    result = joint.optimize(DEFAULT, "parallel")
    assert result["selected"] == "feedforward" and len(result["trials"]) == 3
    monkeypatch.setattr(joint, "study", lambda *a, **kw: sample(False))
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None


def test_upper_guard(monkeypatch):
    monkeypatch.setattr(joint, "study", lambda *args, **kw: sample(True, hi=5.22))
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None


def test_ticket_and_bom(monkeypatch):
    monkeypatch.setattr(
        joint,
        "study",
        lambda f, t, p, u, **kw: sample(u == "4.7" and p != 3300, 4.767 if p == 1500 else 4.8),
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

    monkeypatch.setattr(joint, "check", lambda *a: dict(stress(), passed=False))
    rejected = post("joint").json()
    assert rejected["selected"] is None and rejected["ticket"] is None
    monkeypatch.setattr(joint, "check", stress)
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


@pytest.mark.parametrize("loop_pass,inrush_pass", [(True, False), (False, True)])
def test_wide_requires_independent_reviews(monkeypatch, loop_pass, inrush_pass):
    monkeypatch.setattr(joint, "study", lambda *a, **kw: sample(kw.get("bank") == "wide"))
    monkeypatch.setattr(joint, "check", stress)
    monkeypatch.setattr(joint, "analyze", lambda *a: {"passed": loop_pass})
    monkeypatch.setattr(joint, "screen", lambda *a: {"passed": inrush_pass})
    monkeypatch.setattr(joint, "startup", lambda *a, **kw: pytest.fail("must not proceed"))
    assert joint.optimize(DEFAULT, "parallel")["selected"] is None
