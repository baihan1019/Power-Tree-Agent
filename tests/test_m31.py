import json
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

import pytest

from packages.components.review import review
from packages.components.service import revised_inputs, run
from packages.contracts import DesignInput, PartLock
from packages.engineering.buck import CTX
from packages.engineering.math_buck import feedback


def tb2():
    return DesignInput.model_validate_json(Path("examples/tb2.json").read_bytes())


def test_single_pair_bound():
    profile, p, *_ = revised_inputs()
    refs = next(x for x in profile["specs"] if x["key"] == "vref")
    with localcontext(CTX):
        rank, _ = min(feedback(D(5), [D(refs[k]["value"]) for k in ("min", "typ", "max")], D(0), p))
    assert rank[0] > D("0.03")


def test_frozen_series():
    snap, d = run(revised=True)
    assert d == run(revised=True)[1]
    assert d["audit"]["samples"] == 32
    assert d["audit"]["dcVerdict"] == "PASS" and D(d["audit"]["worst"]) < D("0.03")
    assert d["bom"]["electrical"] == "UNKNOWN" and d["bom"]["status"] == "DRAFT"
    assert {"EFFECTIVE_CAP_UNKNOWN", "RIPPLE_MARGIN_REVIEW", "SERIES_TEMPLATE_REVIEW"} <= {
        x["code"] for x in d["bom"]["issues"]
    }
    assert all(r["stock"] == "UNKNOWN" for r in d["bom"]["procurement"])
    assert len(d["selection"]["items"]) == 11
    assert not any(r["lcscId"] == "C54157512" for r in d["bom"]["procurement"])
    assert len([x for x in d["rejections"] if x.get("fbError") and D(x["fbError"]) > D("0.03")]) == 2
    top = next(i for i in d["selection"]["items"] if i["role"] == "Rtrim")
    assert top["part"]["lcscId"] == "C3936603"
    assert D(d["audit"]["banks"]["Cout"]["strictMinF"]) > D("22e-6") * D("0.8")
    assert D(d["audit"]["symmetricRippleCeilingVpp"]) < D("0.05")
    assert D(
        next(x["result"]["value"] for x in d["result"]["steps"] if x["metric"] == "cffEstimate")
    ) > D("80e-12")
    next(x for x in d["result"]["steps"] if x["metric"] == "vLow")["result"]["value"] = "5"
    with pytest.raises(ValueError, match="DIVIDER_AUDIT_FAILED"):
        review(tb2(), snap, d)


def test_template_and_instances():
    t = json.loads(Path("packages/engineering/template-trim.json").read_bytes())
    slots = {x["role"]: x for x in t["slots"]}
    _, d = run(revised=True)
    for k, slot in slots.items():
        parts = [i for i in d["selection"]["items"] if i["role"] == k]
        assert slot["minCount"] <= len(parts) <= slot["maxCount"]
        assert [i["slot"] for i in parts] == list(range(1, len(parts) + 1))
    assert slots["Rtop"]["pinRoles"] == {"A": "VOUT", "B": "FB_MID"}
    assert slots["Rtrim"]["pinRoles"] == {"A": "FB_MID", "B": "FB"}
    assert slots["Cff"]["pinRoles"] == {"A": "VOUT", "B": "FB"}
    for c in d["result"]["choices"]:
        assert c["itemIds"] == [i["id"] for i in d["selection"]["items"] if i["role"] == c["role"]]


def test_lock_legacy_and_no_implicit_replacement():
    d = tb2()
    d.locks = [
        PartLock(
            nodeId="n_buck",
            role="Rtop",
            manufacturer="YAGEO",
            mpn="RT0603BRD07105KL",
            lcscId="C861072",
            reason="keep",
        )
    ]
    _, r = run(d, revised=True)
    assert r["audit"]["dcVerdict"] == "FAIL" and not r["audit"]["series"]
    assert all(i["role"] != "Rtrim" for i in r["selection"]["items"])
    d.locks = [
        PartLock(
            nodeId="n_buck",
            role="Cin",
            manufacturer="TORCH",
            mpn="CC1210X7R25V226KN",
            lcscId="C54157512",
            reason="keep",
        )
    ]
    with pytest.raises(ValueError, match="LOCK_CONFLICT"):
        run(d, revised=True)


def test_ic_layout_is_flagged():
    _, d = run(revised=True)
    audit = d["landPattern"]
    assert audit["state"] == "REVIEW_REQUIRED"
    assert D(audit["dimensions"]["rowSpacing"]["maxAbsDelta"]) > D("0.39")
    assert D(audit["dimensions"]["pitch"]["maxAbsDelta"]) < D("0.001")
    assert d["bom"]["edaMapping"] == "UNKNOWN"
