"""Read-only fixed catalog probe. No paths or query code from callers."""

import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from packages.guardrails.policy import authorize

QUERY = """const out=[];
for(const id of ["C191884","C329892","C54157512","C14663","C1666","C861072","C667050","C966681","C3016341","C386099","C45986924","C19679999","C3936603","C1863104","C53084530"]){
const matches=await eda.lib_Device.getByLcscIds(id,undefined,true);
const list=[];
for(const x of matches){
const d=await eda.lib_Device.get(x.uuid,x.libraryUuid);
const s=d.symbol||x.symbol,f=d.footprint||x.footprint;
const g=s&&await eda.lib_Symbol.getGeometry(s.uuid,s.libraryUuid);
const h=f&&await eda.lib_Footprint.getGeometry(f.uuid,f.libraryUuid);
list.push({uuid:x.uuid,library:x.libraryUuid,name:d.name,mpn:x.otherProperty?.["Manufacturer Part"],brand:x.otherProperty?.Manufacturer,code:x.otherProperty?.["Supplier Part"],package:x.otherProperty?.["Supplier Footprint"],datasheet:x.otherProperty?.Datasheet,desc:x.description,footprintName:x.footprintName,symbol:s,footprint:f,pins:g?.pins.map(p=>[p.pinNumber,p.pinName]),pads:h?.pads,box:h?.bodyBBox})}out.push({id,list})}return out"""


SYMBOL_QUERY = """const rows=[];
for (const id of ["061a2c804ac94030b09af596bddca03c", "2752cf2870b14e1083cf221f3e54f2ff", "30ccf4c038be4e8a819aa3e046948995", "3bfe7e45e3864f9383f9059d632dc3cd", "a59cac53d1924ae58f14ea83cab1bd83", "b165a9c6cae8402ba7229c917864be5a", "cb32b6eb785a463080aff40dd8bcb301", "d0cf65aaa155418eb910da31c2ea7b9f"]) {
const geometry=await eda.lib_Symbol.getGeometry(id,"0819f05c4eef4c71ace90d822a990e87");
if(!geometry) throw Error("Missing symbol");
rows.push({id,geometry});
}
return rows"""


BRANCH_QUERY = (
    QUERY[: QUERY.index("for(const id")]
    + """const ids=[]; await eda.lib_Device.getByLcscIds('C7722',undefined,true); await new Promise(r=>setTimeout(r,2500));
for(const name of ["0603WAF1152T5E","FNR4030S100MT","0603WAF1151T5E","0603WAF1002T5E","0603WAF8872T5E","0603WAF8871T5E","0603WAF1132T5E","0603WAF8662T5E","0603CG100J500NT"]){
const hits=await eda.lib_Device.search(name);
for(const h of hits.slice(0,3)){if(/^C[0-9]+$/.test(h.supplierId)&&!h.supplierId.startsWith("C99")) ids.push(h.supplierId);}
}
for(const id of [...new Set(ids),"C404027","C7722","C15849","C19666","C167869","C2480","C25804","C22775","C14663","C1666","C19679999","C1863104","C3936603","C965555","C29583","C19702","C22859","C87148","C81598","C13585","C51018"]"""
    + QUERY[QUERY.index("){", QUERY.index("for(const id")) :]
)


def probe(*, symbols=False, branches=False):
    authorize("READ_SYMBOL")
    exe = shutil.which("lceda-pro")
    if not exe:
        raise RuntimeError("Missing lceda-pro")

    def cli(*args):
        r = subprocess.run([exe, *args], capture_output=True, timeout=90, check=True)
        j = json.loads(r.stdout)
        if not j["ok"]:
            raise RuntimeError(j.get("error", {}).get("code"))
        return j["value"]

    before = {x["sessionId"] for x in cli("session", "list")}
    sid = cli("open", "--headless", "true")["sessionId"]
    if sid in before:
        raise RuntimeError("Unexpected session reuse")
    try:
        d = cli("doctor")
        if not d["connected"] or not d["versionMatch"] or not d["bridgeVersion"].startswith("4.1.126."):
            raise RuntimeError("Verify local client and bridge")
        result = cli(
            "invoke",
            "--session",
            sid,
            "--code",
            SYMBOL_QUERY if symbols else BRANCH_QUERY if branches else QUERY,
        )
    finally:
        closed = cli("session", "close", "--session", sid, "--destroy")
    if closed["status"] != "closed":
        raise RuntimeError("Session close not verified")
    for row in result:
        for match in row.get("list", []):
            match.pop("desc", None)
            for pad in match.get("pads", []):
                pad.pop("padId", None)
                pad.pop("bbox", None)
    return {
        "bridge": d["bridgeVersion"],
        "capturedAt": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "sessionClosed": True,
        "rows": result,
    }


if __name__ == "__main__":
    Path("work").mkdir(exist_ok=True)
    Path("work/m3-readback.json").write_text(
        json.dumps(probe(), ensure_ascii=False, indent=2), encoding="utf8"
    )
