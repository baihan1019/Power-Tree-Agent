import csv
import io
from decimal import Decimal as D
from pathlib import Path

import pytest

from packages.components.qualification import HEAD, benchmark, geometry
from packages.components.service import revised_inputs, run
from packages.contracts import DesignInput


@pytest.fixture(scope="module")
def tb():
    d = DesignInput.model_validate_json(Path("examples/tb2.json").read_bytes())
    r = run(d, revised=True)[1]
    profile, plan, *_ = revised_inputs()
    return d, r, profile, plan


def record(tb, idx=1, **kwargs):
    rows = list(csv.reader(io.StringIO(tb[1]["bench"]["template"].lstrip("\ufeff"))))
    for k, v in {"source_sha256": "c" * 64, **kwargs}.items():
        rows[idx][HEAD.index(k)] = v
    f = io.StringIO()
    csv.writer(f).writerows(rows)
    return f.getvalue()


def full():
    return {
        "vavg_V": "5",
        "vmin_V": "4.975",
        "vmax_V": "5.025",
        "iin_A": "0.5",
        "tj_C": "70",
        "cin_uF": "14",
        "cin_esr_mOhm": "8",
        "cout_uF": "28",
        "cout_esr_mOhm": "5",
        "inductor_uH": "40",
    }


def test_empty_and_scoped(tb):
    b = tb[1]["bench"]
    assert b["counts"] == {"UNKNOWN": 36, "FAIL": 0, "PASS": 0}
    assert benchmark(*tb, text=b["template"])["status"] == "UNKNOWN"
    r = benchmark(*tb, text=record(tb, **full()))
    assert r["counts"] == {"UNKNOWN": 35, "FAIL": 0, "PASS": 1}
    assert D(r["rows"][0]["metrics"]["loss_W"]) == D("0.5")
    assert r["release"] is False
    assert tb[1]["bom"]["status"] == "DRAFT"


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("vin_V", "12", "CASE_OR_SELECTION_MISMATCH"),
        ("selection", "sel_old", "CASE_OR_SELECTION_MISMATCH"),
        ("source_sha256", "", "SOURCE_HASH_REQUIRED"),
        ("iin_A", "NaN", "INVALID_NUMBER"),
        ("cin_uF", "=1", "INVALID_NUMBER"),
        ("cout_uF", "-1", "OUT_OF_RANGE"),
        ("step_max_V", "6", "UNEXPECTED_METRIC"),
    ],
)
def test_bad(tb, field, value, code):
    with pytest.raises(ValueError, match=code):
        benchmark(*tb, text=record(tb, **{**full(), field: value}))


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("vmin_V", "4.97", "RIPPLE"),
        ("vmax_V", "5.16", "vmax_V_WINDOW"),
        ("iin_A", "2.1", "SOURCE"),
        ("iin_A", "0.3", "POWER_BALANCE"),
        ("tj_C", "126", "TJ"),
        ("cin_uF", "10", "CIN_EFFECTIVE"),
        ("cin_esr_mOhm", "600", "INPUT_RIPPLE"),
        ("cout_uF", "15", "CROSSOVER"),
        ("cout_esr_mOhm", "400", "STEP_CAP"),
        ("inductor_uH", "20", "L_EFFECTIVE"),
    ],
)
def test_limit(tb, field, value, code):
    r = benchmark(*tb, text=record(tb, **{**full(), field: value}))
    assert r["status"] == "FAIL" and code in r["rows"][0]["failed"]


def test_step(tb):
    values = {"step_min_V": "4.75", "step_max_V": "5.25", "recovery_us": "1000"}
    assert benchmark(*tb, text=record(tb, 3, **values))["rows"][2]["status"] == "PASS"
    values["recovery_us"] = "1000.01"
    assert benchmark(*tb, text=record(tb, 4, **values))["rows"][3]["failed"] == ["RECOVERY"]
    assert benchmark(*tb, text=record(tb, 2, vmin_V="4"))["status"] == "FAIL"


def test_sha_and_replay(tb):
    doc = record(tb, **full())
    with pytest.raises(ValueError, match="DUPLICATE_CASE"):
        benchmark(*tb, text=doc + doc.splitlines()[1])
    assert benchmark(*tb, text=doc) == benchmark(*tb, text=doc)
    other = record(tb, **{**full(), "tj_C": "71"})
    assert benchmark(*tb, text=doc)["evidenceDigest"] != benchmark(*tb, text=other)["evidenceDigest"]


def test_package(tb):
    rows = revised_inputs()[3]
    g = geometry(rows, tb[1]["selection"])
    assert len(g["pads"]) == 6 and g["state"] == "REVIEW_REQUIRED"
    assert D(g["pads"][0]["shiftMm"][1]) == D("-0.200904")
    assert D(g["pads"][0]["sideExtensionMm"]) == D("20.945") * D("0.0254") / 2 - D("0.25") - abs(
        D("0.95") - D("37.4") * D("0.0254")
    )
    rows[0]["list"][0]["pads"][0]["rotation"] = 90
    with pytest.raises(ValueError, match="PAD_ORIENTATION"):
        geometry(rows, tb[1]["selection"])
