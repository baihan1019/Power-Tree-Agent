import csv
import json
from decimal import Decimal as D
from decimal import localcontext
from hashlib import sha256
from pathlib import Path

from packages.contracts import DesignInput
from packages.engineering import snapshots
from packages.engineering.audit import audit
from packages.engineering.buck import CTX, preview
from packages.engineering.math_buck import cripple, crossover, cstep, inductance, ripple


def baseline():
    x = json.loads(Path("examples/tb1.json").read_bytes())
    v, i, f, k, step, dev, vr = [
        D(x[n]) for n in ("vo", "io", "fs", "kind", "step", "deviation", "ripple")
    ]
    vin = D(x["vin"][1])
    t = x["template"]
    with localcontext(CTX):
        L = D(t["L_uH"]) / 10**6
        di = ripple(vin, v, L, f)
        actual = {
            "L_uH": inductance(vin, v, i, f, k) * 10**6,
            "Cstep_uF": cstep(step, f, dev * v) * 10**6,
            "Cripple_uF": cripple(di, f, vr) * 10**6,
        }
        checks = {
            key: abs(y - D(x["expected"][key][0])) <= D(x["expected"][key][1])
            for key, y in actual.items()
        }
        template = {
            "di_A": di,
            "vNom_V": D("0.596") * (1 + D(t["top"]) / D(t["bottom"])),
            "fo_Hz": crossover(v, D(t["C_uF"]) / 10**6),
            "cff_F": D(t["cff_pF"]) * D("1e-12"),
            "Irms_A": (i**2 + (di / D("0.8")) ** 2 / 12).sqrt(),
            "Ipeak_A": i + di / D("1.6"),
        }
        if not all(checks.values()):
            raise ValueError(checks)
        return {
            "fixture": x,
            "actual": actual,
            "checks": checks,
            "templateReplay": template,
            "electricalVerdict": "UNKNOWN",
        }


def main():
    root = Path("docs/milestones/M2")
    root.mkdir(exist_ok=True, parents=True)

    def save(name, x):
        (root / name).write_text(
            json.dumps(x, ensure_ascii=False, default=str, indent=2) + "\n", encoding="utf8"
        )

    save("tb1.json", baseline())
    data = Path("examples/tb2.json").read_bytes()
    d = DesignInput.model_validate_json(data)
    profile, p = snapshots()

    def digest(obj):
        return sha256(
            json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()

    hashes = []
    for _ in range(3):
        r = preview(d, profile, p, "design_tb2")
        hashes.append(digest(r.model_dump()))
    if len(set(hashes)) != 1:
        raise ValueError("nondeterministic result")
    report = {
        "hashes": hashes,
        "profile": digest(profile),
        "plan": digest(p),
        "design": digest(d.model_dump(by_alias=True)),
        "models": [],
        "audit": audit(r, d, p),
    }
    save("replay.json", report)
    (root / "calculation.json").write_text(r.model_dump_json() + "\n", encoding="utf8")
    with (root / "corner-matrix.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        cols = [
            "idealInput",
            "ton",
            "toff",
            "ccmRipple",
            "iPeak",
            "iValley",
            "iRms",
            "inputRipple",
            "outputRipple",
            "capRms",
        ]
        w.writerow(
            ["corner", "vin_V", "iout_A", "ta_degC", "vo_V", "fs_Hz", "L_H", *cols, "model", "flags"]
        )
        for c in r.corners:
            steps = {s.metric: s for s in r.steps if s.cornerId == c.id}
            w.writerow(
                [
                    c.id,
                    c.vin.value,
                    c.iout.value,
                    c.ambient.value,
                    *(c.overrides[k].value for k in ("vo", "fs", "L")),
                    *(steps[k].result.value if k in steps and steps[k].result else "" for k in cols),
                    "CCM_ESTIMATE" if "iPeak" in steps else "UNKNOWN",
                    "|".join(k + "=" + s.status for k, s in steps.items() if s.status != "PASS"),
                ]
            )
    print("M2 REPLAY OK", report["audit"], "design", r.verdict)


if __name__ == "__main__":
    main()
