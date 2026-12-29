import json
from pathlib import Path

from packages.simulation import chips


def test_bounded_threads(monkeypatch):
    def fake(args, *, cwd, env, **kwargs):
        assert env["OMP_NUM_THREADS"] == env["OPENBLAS_NUM_THREADS"] == "1"
        assert "set num_threads=1" in (cwd / "run.cir").read_text()
        (cwd / "log").write_text("endtime = 0.007")
        return chips.subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(chips, "prepare", lambda root: None)
    monkeypatch.setattr(chips.shutil, "which", lambda _: "mock")
    monkeypatch.setattr(chips.subprocess, "run", fake)
    assert chips._simulate("test", {"endtime": "max time"})["endtime"] == 0.007


def test_cold_evidence():
    for ramp, error in [(100, "INPUT_INRUSH"), (250, "v5")]:
        r = json.loads(Path(f"docs/milestones/M5/cold{ramp}.json").read_text())
        assert r["errors"] == [error] and not r["passed"]
        assert r["metrics"]["inputPeakA"] == round(26.4 * 12 / ramp, 6)
        assert all(r["metrics"][n + "final"] > 0 for n in ("v5", "v33", "out"))
