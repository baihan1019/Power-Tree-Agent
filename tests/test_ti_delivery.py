import json
from pathlib import Path

import pytest

from apps.api.src.main import digest
from packages.adapters.lceda.draft import verify_tree_evidence
from packages.circuit_ir.protected import protected
from packages.simulation.protected import DEFAULT


def test_review_binds_passes_and_threshold():
    sheet = protected(DEFAULT, "parallel", 3300)
    r = json.loads(Path("docs/milestones/M5/ti-tree-parallel.json").read_bytes())
    trial = {
        "eachPF": 3300,
        "code": "C190576",
        "minPM": sheet["protection"]["proposal"]["minPM"],
        "requiredPM": 50,
        "result": r,
    }
    report = {
        "sheetDigest": digest(sheet),
        "topology": "parallel",
        "trials": [trial],
        "productionReady": False,
    }
    verify_tree_evidence(sheet, report)
    trial["requiredPM"] = 55
    with pytest.raises(RuntimeError, match="TI_PAIR"):
        verify_tree_evidence(sheet, report)
    trial["requiredPM"] = 50
    r["passes"]["supply"]["netlistSHA256"] = "wrong"
    with pytest.raises(RuntimeError, match="TI_PROFILE"):
        verify_tree_evidence(sheet, report)
