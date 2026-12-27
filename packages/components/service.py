import json
from datetime import UTC, datetime
from pathlib import Path

from packages.adapters.lcsc.catalog import digest, offline
from packages.circuit_ir.diagnostic import diagnostic
from packages.circuit_ir.symbols import study
from packages.contracts import DesignInput
from packages.engineering import frozen, snapshots

from .procurement import export_csv
from .qualification import benchmark, geometry
from .resolve import resolve
from .review import land_pattern, review


def inputs():
    eda = json.loads(Path("examples/eda-m3.json").read_bytes())
    if digest(eda) != "864af022a4d7b91c9787dec4c612af79a77049595a1462715ceef57b3c8ea3bd":
        raise ValueError("EDA_DRIFT")
    reference = {r["id"]: digest(r["list"][0]) for r in eda["rows"] if len(r["list"]) == 1}
    raw = Path("examples/catalog-m3.json").read_bytes()
    if digest(json.loads(raw)) != "2aca3e79e4df904664a52693884080bb19053d801d811e96985ca08790716fdf":
        raise ValueError("CATALOG_DRIFT")
    snap = offline(raw)
    return *snapshots(), snap, eda["rows"], reference


def revised_inputs():
    profile, plan = snapshots()
    eda = json.loads(Path("examples/eda-m31.json").read_bytes())
    raw = Path("examples/catalog-m31.json").read_bytes()
    if digest(eda) != "0ff2e9e382de76924a0fddcc5071efe8ac4d4603a5077b7f186ab7fca13643dd":
        raise ValueError("EDA_DRIFT")
    if digest(json.loads(raw)) != "6e08ea243cbb36b05f850c3f1237995d947dbe731eda79cb17d7981226923d9d":
        raise ValueError("CATALOG_DRIFT")
    reference = {r["id"]: digest(r["list"][0]) for r in eda["rows"] if len(r["list"]) == 1}
    template = frozen("template-trim", "17bee1def50f035c5be6ac0863da05c9a205adb38861cd09970cf0bebd5c38a5")
    plan.update(
        version="0.3.1",
        pendingCatalogReview=["C54157512"],
        seriesTemplate={"id": template["id"], "kind": "DeviceTemplate", "hash": digest(template)},
    )
    return profile, plan, offline(raw), eda["rows"], reference


def run(design=None, imported=None, *, revised=False, readings=""):
    if design is None:
        design = DesignInput.model_validate_json(Path("examples/tb2.json").read_bytes())
    profile, plan, snap, rows, ref = revised_inputs() if revised else inputs()
    if imported is not None:
        snap = offline(imported)
    data = resolve(design, profile, plan, snap, rows, ref, datetime.now(UTC))
    if revised:
        data["audit"] = review(design, snap, data)
        data["landPattern"] = land_pattern(rows, data["selection"])
        data["padAudit"] = geometry(rows, data["selection"])
        data["bench"] = benchmark(design, data, profile, plan, readings)
    return snap, data


def view(design):
    snap, d = run(design, revised=True)
    bom = d["bom"]
    items = d["selection"]["items"]
    table = []
    for item in items:
        p = next(x for x in snap.products if x.id == item["productId"])
        order = next(x for x in bom["procurement"] if item["id"] in x["itemIds"])
        table.append(
            {
                **item["part"],
                "role": item["role"],
                "refdes": item["refdes"],
                "nominal": p.nominal,
                "tolerance": p.tolerance,
                "stock": order["stock"],
                "total": order["requiredQty"],
                "tiers": [t.model_dump() for o in p.offers for t in o.tiers],
                "expiresAt": order["expiresAt"],
                "source": next(e.locator for e in snap.evidence if e.id == p.datasheetId),
                "mapping": item["binding"]["state"],
            }
        )
    csv = export_csv(items, bom["procurement"], snap).decode("utf8")
    return {
        "rows": table,
        "connectivity": diagnostic(d),
        "layoutStudy": study(d),
        "audit": d.get("audit"),
        "landPattern": d["landPattern"],
        "padAudit": d["padAudit"],
        "bench": d["bench"],
        "bom": bom,
        "rejections": d["rejections"],
        "csv": csv,
        "capturedAt": snap.capturedAt,
    }
