from decimal import Decimal as D
from decimal import localcontext
from itertools import product
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.src.main import app
from packages.contracts import DesignInput, Q
from packages.engineering import snapshots
from packages.engineering.audit import audit
from packages.engineering.buck import CTX, preview
from packages.engineering.math_buck import E96, feedback, series
from scripts.m2_report import baseline


@pytest.fixture
def case():
    return DesignInput.model_validate_json(Path("examples/tb2.json").read_bytes()), *snapshots()


def test_tb1():
    assert all(baseline()["checks"].values())


def test_e96(case):
    assert len(set(E96)) == 96 and sorted(E96) == list(E96)
    assert series([976, 1020]) == [976, 1000, 1020]
    p = case[2]
    refs = list(map(D, ["0.581", "0.596", "0.611"]))
    with localcontext(CTX):
        t = D("0.00075")
        for top, bottom in [([100000, 107000], [13000, 14700]), (p["top"], p["bottom"])]:
            p.update(top=top, bottom=bottom)
            got = min(feedback(D(5), refs, t, p))[0]
            ranks = []
            for a, b in product(series(top), series(bottom)):
                if refs[2] / (b * (1 - t)) > D(p["dividerMaxA"]):
                    continue
                vs = [
                    v * (b * (1 + y) + a * (1 + x)) / (b * (1 + y))
                    for v, x, y in product(refs, [-t, t], [-t, t])
                ]
                nom = refs[1] * (a + b) / b
                ranks.append((max(abs(v - 5) for v in vs) / 5, abs(nom - 5) / 5, nom**2 / (a + b), a, b))
            assert got[-2:] == min(ranks)[-2:]


@pytest.mark.parametrize(
    "mode,code",
    [
        ("cross", "TOPOLOGY_RANGE"),
        ("overload", "INPUT_OVERLOAD"),
        ("ton", "TON_TYPICAL"),
        ("sat", "INDUCTOR_SATURATION"),
        ("bias", "EFFECTIVE_CAP_UNKNOWN"),
        ("fb", "FB_TOLERANCE"),
        ("zero", "RULE_OUT_OF_DOMAIN"),
        ("empty", "NO_FEASIBLE_PART"),
        ("profile", "PROFILE_MISSING"),
        ("rms", "INDUCTOR_RMS"),
        ("source", "INPUT_OVERLOAD"),
        ("esr", "ESR_LIMIT"),
    ],
)
def test_limits(case, mode, code):
    d, profile, p = case
    load = d.requirements.loads[0]
    src = d.requirements.source
    if mode == "cross":
        src.voltage.min.value = "5"
    if mode == "overload":
        load.continuous.value = "2.1"
    if mode == "source":
        src.continuousLimit.value = "0.1"
    if mode == "ton":
        src.voltage.max.value = "28"
        load.voltage.value = d.tree.nodes[3].target.value = "1.2"
    if mode == "sat":
        p["isat"] = "2"
    if mode == "zero":
        load.light.value = "0"
    if mode == "empty":
        p["inductors_uH"] = []
    if mode == "profile":
        profile = None
    if mode == "rms":
        p["ratedRms"] = "0.7"
    if mode == "esr":
        p["esrOut"] = "1"
    r = preview(d, profile, p)
    assert code in {x.code for x in r.issues}
    assert r.verdict != "PASS"
    if mode == "zero":
        assert all(b.reserve is None for b in r.budgets if b.totalOutput.value == "0")
    if mode == "ton":
        assert next(x for x in r.issues if x.code == code).verdict == "UNKNOWN"


def test_audit_and_repeat(case, monkeypatch):
    d, _profile, p = case
    monkeypatch.setattr("socket.socket.connect", lambda *a: pytest.fail("network"))
    r = preview(*case)
    assert audit(r, d, p)["checkedCCM"] > 0
    assert len({preview(*case).model_dump_json() for _ in range(3)}) == 1
    next(s for s in r.steps if s.metric == "iPeak").result.value = "0"
    with pytest.raises(ValueError):
        audit(r, d, p)
    p["lTolerance"] = "0.4"
    p["effectiveRatio"] = "0.5"
    d.requirements.loads[0].tolerance = "0.04"
    r = preview(*case)
    assert r.verdict == "UNKNOWN"
    assert next(c for c in r.choices if c.role == "L").nominal.number("H") > D("47e-6")
    assert next(c for c in r.choices if c.role == "Cout").effective is not None


def test_preview_api(case):
    c = TestClient(app)
    url = "/api/v1/buck/preview"
    data = case[0].model_dump(by_alias=True)
    assert c.post(url, json=data).status_code == 403
    h = {
        "Origin": "http://testserver",
        "X-PT-Token": c.get("/api/v1/session").json()["token"],
        "Idempotency-Key": "preview",
    }
    res = c.post(url, json=data, headers=h)
    assert res.status_code == 200 and res.json()["steps"]
    data["requirements"]["loads"][0]["voltage"]["unit"] = "A"
    assert c.post(url, json=data, headers=h).status_code == 422
    for bad in ["NaN", "Infinity", "1e-4", "0." + "0" * 49 + "1"]:
        with pytest.raises(ValueError):
            Q(value=bad, unit="A")
