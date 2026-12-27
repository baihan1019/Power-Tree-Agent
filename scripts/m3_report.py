import json
import sys
from pathlib import Path

from packages.adapters.lcsc.catalog import digest
from packages.components.procurement import export_csv
from packages.components.service import run


def main():
    root = Path("docs/milestones/M3.2")
    root.mkdir(exist_ok=True, parents=True)
    snap, d = run(revised=True)
    items = d["selection"]["items"]
    bom = d["bom"]
    if (
        digest(run(revised=True)[1]) != digest(d)
        or d["result"]["request"]["selectionId"] != bom["selectionId"]
    ):
        raise ValueError("REPLAY_FAILED")
    (root / "measurements.csv").write_bytes(d["bench"]["template"].encode("utf8"))
    for name, value in {
        "measurement-status": d["bench"],
        "pad-comparison": d["padAudit"],
        "catalog-snapshot": snap.model_dump(),
        "audit": d["audit"],
        "land-pattern": d["landPattern"],
        "template": json.loads(Path("packages/engineering/template-trim.json").read_bytes()),
        "binding": d["bindings"],
        "selection": d["selection"],
        "rejections": d["rejections"],
        "resolved-calculation": d["result"],
        "initial-calculation": d["initial"],
        "resolved-bom": bom,
        "revision": {
            "selectionId": bom["selectionId"],
            "snapshotId": bom["offerSnapshotId"],
            "replay": digest(d),
        },
    }.items():
        (root / (name + ".json")).write_text(
            json.dumps(value, ensure_ascii=False, indent=2 if "calculation" not in name else None),
            encoding="utf8",
        )
    for summary in (False, True):
        (root / ("summary.csv" if summary else "bom.csv")).write_bytes(
            export_csv(items, bom["procurement"], snap, summary)
        )
    approved = (
        bom["status"] == "LOCKED"
        and bom["electrical"] == bom["edaMapping"] == bom["identity"] == "PASS"
        and d["result"]["converged"]
        and not any(x["blocking"] for x in bom["issues"])
    )
    print(
        "M3 offline replay OK",
        len(items),
        len(bom["procurement"]),
        bom["status"],
        bom["electrical"],
        "M3-A PASS" if approved else "M3-A BLOCKED",
    )

    if "--gate" in sys.argv and not approved:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
