import csv
import hashlib
from pathlib import Path

from scripts.qualify import assess


def test_empty(tmp_path):
    result = assess(tmp_path)
    assert result["counts"]["UNKNOWN"] == 36
    assert result["instances"] == 11 and result["uniqueBindings"] == 8
    assert result["verdict"] == "BLOCKED" and not result["canWrite"]


def test_mismatched_file(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    path = raw / "scope.bin"
    path.write_bytes(b"unit test only")
    template = Path("docs/milestones/M3.2/measurements.csv")
    rows = list(csv.reader(template.read_text(encoding="utf-8-sig").splitlines()))
    rows[1][-1] = hashlib.sha256(path.read_bytes()).hexdigest()
    rows[1][6] = "5.30"
    with (tmp_path / "measurements.csv").open("w", newline="") as f:
        csv.writer(f).writerows(rows[:2])
    assert assess(tmp_path)["rawMatched"] == 1
    path.write_bytes(b"modified")
    result = assess(tmp_path)
    assert result["rawMatched"] == 0 and result["counts"]["FAIL"] == 1
