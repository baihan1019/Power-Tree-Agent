from copy import deepcopy

import pytest

from packages.circuit_ir.diagnostic import compare, diagnostic, project
from packages.components.service import run


@pytest.fixture(scope="module")
def data():
    return run(revised=True)[1]


def test_sample(data):
    expected = project(data)
    assert data["bom"]["status"] == "DRAFT"
    assert expected["kind"] == "TB2_DIAGNOSTIC_ONLY"
    pins = [pin for n in expected["nets"] for pin in n["endpoints"]] + expected["nc"]
    assert len(pins) == len(set(pins)) == 26
    assert expected["nc"] == ["U1.5"]
    observed = deepcopy(expected)
    observed["nets"].reverse()
    observed["instances"].reverse()
    for net in observed["nets"]:
        net["endpoints"].reverse()
    assert not compare(expected, observed)


@pytest.mark.parametrize(
    "change,code",
    [
        (lambda x: x["nets"][0]["endpoints"].append("U1.1"), "VIN:U1.1:+1"),
        (lambda x: x["nets"][0]["endpoints"].append("C1.1"), "VIN:C1.1:+1"),
        (lambda x: x["nets"][0]["endpoints"].remove("U1.3"), "VIN:U1.3:-1"),
        (lambda x: x["nets"].pop(0), "MISSING:VIN"),
        (lambda x: x["nets"].append(x["nets"][0]), "UNEXPECTED:VIN"),
        (lambda x: x["nets"][0].update(scope="LOCAL"), "NET:VIN"),
        (lambda x: x["nets"][0].update(endpoints=None), "FORMAT"),
        (lambda x: x["instances"][0].update(mpn="wrong"), "IDENTITY:C1"),
        (lambda x: x["instances"][0].update(bindingHash="wrong"), "IDENTITY:C1"),
        (lambda x: x["instances"][0].update(lcscId="C1"), "IDENTITY:C1"),
        (lambda x: x["nc"].clear(), "NC"),
        (lambda x: x.update(selectionId="old"), "CONTEXT:selectionId"),
        (lambda x: x.update(script="unexpected"), "FORMAT"),
    ],
)
def test_difference(data, change, code):
    expected = project(data)
    observed = deepcopy(expected)
    change(observed)
    assert code in compare(expected, observed)


def test_swapped_feedback(data):
    expected = project(data)
    observed = deepcopy(expected)
    nets = {n["name"]: n["endpoints"] for n in observed["nets"]}
    fb, mid = nets["N_BUCK_FB"], nets["N_BUCK_FB_MID"]
    fb[fb.index("R3.2")] = "R3.1"
    mid[mid.index("R3.1")] = "R3.2"
    errors = compare(expected, observed)
    assert "NET:N_BUCK_FB" in errors and "NET:N_BUCK_FB_MID" in errors


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["bom"].update(selectionId="other"),
        lambda d: d["result"].update(verdict="fake"),
        lambda d: d["selection"]["items"].pop(),
        lambda d: d["bindings"].clear(),
    ],
)
def test_stale_group(data, change):
    changed = deepcopy(data)
    change(changed)
    assert diagnostic(changed)["projection"] is None
    assert diagnostic(data)["projection"] is not None
