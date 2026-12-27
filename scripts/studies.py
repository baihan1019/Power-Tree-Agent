"""Build read-only M4/M5 study evidence and deterministic replay data."""

import json
from hashlib import sha256
from pathlib import Path

from packages.circuit_ir.candidate import baseline, compile_tb2, verify
from packages.healing.candidates import repair
from packages.healing.recheck import audit, locate
from packages.simulation.transient import FAULTS, MODEL, simulate
from scripts.rehearse import exercise


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


def main():
    base = Path("docs/milestones")
    four, five = base / "M4", base / "M5"
    c = compile_tb2()
    save(four / "circuit-study.json", c)
    save(four / "recovery.json", exercise())
    save(
        four / "preflight.json",
        {"wires": verify(c), "live": False, "readback": "UNKNOWN", "drc": "UNKNOWN", "gate": "M3_A"},
    )
    save(
        five / "models.json",
        {
            "model": "TB2 averaged educational feedback surrogate v1",
            "modelHash": sha256(MODEL.encode()).hexdigest(),
            "source": "packages/simulation/transient.py",
            "ports": ["GND", "SW", "VIN", "FB", "EN", "BOOT"],
            "siliconValidated": False,
            "excluded": [
                "PFM",
                "switching ripple",
                "thermal",
                "efficiency",
                "protection",
                "bootstrap dynamics",
                "input power",
            ],
            "origin": "project-authored behavioral model",
            "device": "TPS54202DDCR",
            "vendorModel": "UNAVAILABLE",
        },
    )
    save(
        five / "bench.json",
        {
            "vin": [9, 12, 16],
            "loadA": [0.1, 0.8, 0.1],
            "edgeUs": 10,
            "plateauMs": 2,
            "stepV": 0.25,
            "recoveryMs": 1,
            "windowV": 0.15,
            "replayToleranceV": 1e-6,
            "steadyMs": [[2.5, 2.99], [4.5, 5], [6.5, 7]],
        },
    )
    results = []
    healing = {}
    for fault in [None, *FAULTS]:
        if fault:
            healing[fault] = repair(fault)
            healing[fault]["injected"] = FAULTS[fault]
        for v in [9, 12, 16]:
            folder = five / (fault or "reference") / str(v)
            result = simulate(c, v, folder, fault)
            results.append(result)
    for fault in FAULTS:
        baseline.cache_clear()
        replacement = compile_tb2()
        if replacement != c:
            raise RuntimeError("RECHECK_CHANGED")
        regress = []
        changes = []
        for v in [9, 12, 16]:
            after = simulate(replacement, v, five / "recheck" / fault / str(v))
            before = next(r for r in results if r["vin"] == v and not r["fault"])
            if len(before["wave"]) != len(after["wave"]) or any(
                abs(x - y) > 1e-6 for a, b in zip(before["wave"], after["wave"]) for x, y in zip(a, b)
            ):
                raise RuntimeError("REPLAY_DRIFT")
            for window in ("light", "full", "return", "start", "rise", "fall"):
                for metric, value in before["metrics"][window].items():
                    new = after["metrics"][window][metric]
                    if value != new and (value is None or new is None or abs(value - new) > 1e-6):
                        raise RuntimeError("RAW_METRIC_DRIFT")
            observed = next(r for r in results if r["vin"] == v and r["fault"] == fault)
            diagnosis = locate(
                replacement, v, (five / fault / str(v) / "case.cir").read_text(encoding="ascii")
            )
            if diagnosis["fault"] != fault:
                raise RuntimeError("FAULT_CLASSIFICATION")
            changes.append(
                {"vin": v, "diagnosis": diagnosis, "delta": audit(observed["metrics"], after["metrics"])}
            )
            regress.append(after["metrics"])
        healing[fault].update(
            regression=regress,
            changes=changes,
            stop="REGRESSION_FAILED"
            if not all(r["withinStudyLimits"] for r in regress)
            else "MODEL_UNKNOWN",
        )
    for code in ("EMPTY", "LOCKED", "DIVERGED", "LIMIT", "CYCLE"):
        healing[code] = repair(code)
    save(five / "healing.json", healing)
    save(five / "simulation.json", results)
    print(len(results), "scenarios; 9 replays; device UNKNOWN")


if __name__ == "__main__":
    main()
