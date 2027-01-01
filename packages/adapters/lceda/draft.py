"""Single-purpose, create-only native TB2 drawing. No caller project, code, or paths."""

import argparse
import json
import shutil
import subprocess
import uuid
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from packages.adapters.lceda.audit_tb2 import audit
from packages.adapters.lceda.native_page import check_parent, finalize
from packages.circuit_ir.native_design import plan
from packages.circuit_ir.rails import routes
from packages.circuit_ir.tb2_sheet import NOTES, validate

ROOT = Path.home() / "Documents" / "LCEDA-Pro" / "projects"
VERSION = "4.1.126.e878aa07"
LIB = "0819f05c4eef4c71ace90d822a990e87"


def require(value, message):
    if not value:
        raise RuntimeError(message)
    return value


def _cli(*args, source=None):
    exe = require(shutil.which("lceda-pro"), "MISSING_CLIENT")
    result = subprocess.run(
        [exe, *args],
        input=source.encode() if source else None,
        capture_output=True,
        timeout=360,
        check=False,
    )
    body = json.loads(result.stdout)
    require(
        not result.returncode and body.get("ok") is True,
        str(body.get("error") or ("CLI_EXIT", args[0], result.returncode))[:450],
    )
    return body["value"]


@contextmanager
def _session(path=None):
    require(_cli("mode", "query")["mode"] in ("HALF_OFFLINE", "OFFLINE"), "LOCAL_ONLY")
    old = {r["sessionId"] for r in _cli("session", "list")}
    args = ["--path", path.as_posix()] if path else []
    sid = _cli("open", "--headless", "true", *args)["sessionId"]
    require(sid and sid not in old, "SESSION_REUSED")
    require(
        any(
            s["sessionId"] == sid and s["headless"] and s["origin"] == "cli"
            for s in _cli("session", "list")
        ),
        "NOT_OWNED",
    )
    try:
        doctor = _cli("doctor")
        require(
            doctor["connected"] and doctor["versionMatch"] and doctor["bridgeVersion"] == VERSION,
            "BRIDGE_VERSION",
        )
        yield sid
    finally:
        require(
            _cli("session", "close", "--session", sid, "--destroy")["status"] == "closed", "CLOSE_FAILED"
        )


PRELUDE = """
const ensure=(v,msg)=>{if(!v)throw Error(msg);return v};
const get=async p=>{const r=await p;ensure(r?.ok===true, JSON.stringify(r?.error));return r.value};
const project=eda.dmt_Project,sch=eda.dmt_Schematic,editor=eda.dmt_EditorControl;
const persist=async id=>{
 const r=await get(eda.sch_SourceDocument.waitForPersistReady({projectId:id,timeoutMs:60000}));
 ensure(!r.notApplicable && !r.pendingDocs?.length,'not persisted');
};
const check=async(id,name)=>{
 const p=await project.getCurrentProjectInfo();
 ensure(p?.uuid===id && p.friendlyName===name,'wrong project');
};
const pageInfo=async(id,name)=>{
 await check(id,name);
 const ss=await sch.getAllSchematicsInfo();
 ensure(ss.length===1&&ss[0].parentProjectUuid===id&&ss[0].page.length===1,'unexpected sheets');
 const page=ss[0].page[0];
 return {uuid:page.uuid,ctx:{projectId:id,schematicName:ss[0].name,pageName:page.name}};
};
const activate=async page=>{
 const tab=ensure(await editor.openDocument(page.uuid),'tab');
 ensure(await editor.waitForDocumentReady(tab,30000),'document not ready');
 ensure((await eda.sch_Document.waitForAllDocsConsistent()).ok,'not consistent');
};
"""


def _run(sid, code, **params):
    return _cli(
        "invoke",
        "--session",
        sid,
        "--timeout",
        "300000",
        "--code-file",
        "-",
        source="const cfg=" + json.dumps(params, ensure_ascii=True) + ";" + PRELUDE + code,
    )


CREATE = """
ensure(eda.sys_Environment.isClient() && !await project.getCurrentProjectInfo(),'not empty');
const id=ensure(await project.createProject(cfg.name,cfg.name,undefined,undefined,
    'Power Tree - DRAFT ONLY',undefined,'eprj3'),'create failed');
await new Promise(r=>setTimeout(r,1200));
if(!await project.getCurrentProjectInfo()) await project.openProject(id);
// Wait only for an empty session. Never switch away from another project.
for(let n=0;n<240;n++){
 const p=await project.getCurrentProjectInfo();
 if(p){
   ensure(p.uuid===id && p.friendlyName===cfg.name,'wrong project');
   break;
 }
 if(n===80 && !await project.getCurrentProjectInfo())await project.openProject(id);
 await new Promise(r=>setTimeout(r,250));
}
await check(id,cfg.name);
ensure(await project.waitForReady(id,30000),'project pending');
await check(id,cfg.name);
for(let n=0;n<400;n++){
 const docs=await sch.getAllSchematicsInfo();
 if(docs.length===1&&docs[0].page?.length===1)break;
 await new Promise(r=>setTimeout(r,100));
}
const page=await pageInfo(id,cfg.name);
await activate(page);
const list=JSON.parse(await eda.sch_Netlist.getNetlist());
ensure(Object.keys(list.components).length===0,'not blank');
await persist(id);
return {id,page:page.uuid};
"""

PLACE = """
const {id,name,parts,library}=cfg,page=await pageInfo(id,name);
ensure(page.uuid===cfg.page,'page drift');
const resolved=[];
for (const item of parts){
 const matches=await eda.lib_Device.getByLcscIds(item.code,undefined,true);
 ensure(matches.length===1,'not unique '+item.code);
 const d=matches[0];
 ensure(d.libraryUuid===library && d.name===(item.device||item.mpn) &&
   d.otherProperty?.['Manufacturer Part']===item.mpn && d.otherProperty?.['Supplier Part']===item.code,'identity '+item.ref);
 const g=await eda.lib_Symbol.getGeometry(d.symbol.uuid,d.symbol.libraryUuid);
 ensure(g?.pins.length===(item.ref==='U4'?9:item.ref==='U1'?6:['U2','U3'].includes(item.ref)?5:2),'symbol '+item.ref);
 resolved.push(item);
}
const points={},ids={};
for (const item of resolved){
 await check(id,name);
 const r=await get(eda.sch_SourcePrimitiveComponent.add({...page.ctx,libraryUuid:library,
   name:item.device||item.mpn,x:item.x,y:item.y,rotation:item.rotation,designator:item.ref}));
 ensure(r.designator===item.ref&&r.primitiveId,'reference');
 const pins=await get(eda.sch_SourcePin.getGeometry({...page.ctx,primitiveId:r.primitiveId}));
 for(const pin of pins){
   const key=item.ref+'.'+pin.pinNumber;
   ensure(!points[key],'duplicate pin');
   points[key]=[pin.x,pin.y];ids[key]=[r.primitiveId,pin.pinId];
 }
}
await persist(id);
return {points,nc:cfg.noConnects.map(k=>ids[k])};
"""

WIRE = """
const {id,name,wires,texts,nc}=cfg,page=await pageInfo(id,name);
ensure(page.uuid===cfg.page,'page drift');
for(const [primitiveId,pinId] of nc)await get(eda.sch_SourcePin.setNoConnect({...page.ctx,primitiveId,pinId,noConnect:true}));
for(const w of wires){
 await check(id,name);
 const opt={...page.ctx,line:w.line,net:w.name};
 await get(eda.sch_SourcePrimitiveWire.add(opt));
}
for(const [x,y,text] of texts)
 await get(eda.sch_SourcePrimitiveText.add({...page.ctx,x,y,text}));
await persist(id);
return true;
"""

READ = """
const {id,name}=cfg;
// An opened manifest can be ready before the active project becomes visible.
// Poll empty sessions only. Never navigate away from an unexpected project.
for(let n=0;n<150;n++){
 const p=await project.getCurrentProjectInfo();
 if(p){
   ensure(p.uuid===id && p.friendlyName===name,'wrong project');
   break;
 }
 if(n===75 && !await project.getCurrentProjectInfo()) await project.openProject(id);
 await new Promise(r=>setTimeout(r,200));
}
await check(id,name);
ensure(await project.waitForReady(id,30000),'project pending');
const page=await pageInfo(id,name);
ensure(page.uuid===cfg.page,'page drift');
await activate(page);
await new Promise(r=>setTimeout(r,2000));
const net=JSON.parse(await eda.sch_Netlist.getNetlist());
const drc=await eda.sch_Drc.check(false,false,true);
const svg=await eda.sch_ManufactureData.getSvgFile();
await persist(id);
return {net,drc,svg:await svg.text()};
"""


def _deliver(project, work, result, geometry, ti_review=None):
    print(str(result["drc"])[:380])
    sheet = plan(**json.loads((work / "plan.json").read_bytes())["request"])
    report = audit(result, sheet)
    report["request"] = sheet["request"]
    for component in result["net"]["components"].values():
        props = component["props"]
        if props["Designator"] == "R2" and sheet["kind"] == "VARIABLE_DRAFT":
            require(props["Value"] == sheet["calculation"]["label"], "DIVIDER_VALUE")
        elif props["Designator"] in NOTES:
            ref = props["Designator"]
            expected = sheet.get("changedValues", {}).get(ref, NOTES[ref][2])
            require(props["Value"] == expected, "VALUE_LABEL")
    validate(sheet, geometry["points"])
    (page,) = project.rglob("*.esch2")
    marks = []
    for line in page.read_text(encoding="utf8").splitlines():
        if '"NO_CONNECT"' in line and "||" in line:
            attr = json.loads(line.split("||", 1)[1].removesuffix("|"))
            if attr.get("key") == "NO_CONNECT" and attr.get("value") == "yes":
                marks.append(attr["parentId"])
    require(sorted(marks) == sorted(n[1] for n in geometry["nc"]), "NC_MARKER")
    _, _, parent = check_parent(page)
    status = _cli("format", "validate", "--file", page.as_posix(), "--max-problems", "5")
    summary = status["summary"]
    require(
        all(
            i["code"] == "REF_UNVERIFIABLE" and i["field"] == "schematic" and i["value"] == parent
            for i in status["problems"]
        ),
        "REFERENCE",
    )
    require(
        summary["error"] == 0 and summary["warning"] == 0,
        "FORMAT",
    )
    report.update(
        parentVerified=True,
        formatSummary=summary,
        noConnect=[p for p, n in sheet["pins"].items() if n == "NC"],
        bridgeVersion=VERSION,
    )
    output = Path("outputs")
    output.mkdir(exist_ok=True)
    bundle = output / (project.name + ".zip")
    files = {}
    for path in project.rglob("*"):
        require(
            not path.is_symlink()
            and not path.is_junction()
            and path.resolve().is_relative_to(project.resolve()),
            "PROJECT_LINK",
        )
        if path.is_file():
            files[path.relative_to(project.parent).as_posix()] = path.read_bytes()
    require(f"{project.name}/{project.name}.eprj3" in files, "MANIFEST")
    if "protection" in sheet:
        from packages.circuit_ir.protected import bom_csv

        files["BOM.csv"] = bom_csv(sheet).encode("utf-8-sig")
        if ti_review is not None:
            import hashlib

            from packages.circuit_ir.protected import digest

            require(ti_review["sheetDigest"] == digest(sheet), "TI_SHEET")
            evidence = ti_review | {"bomSHA256": hashlib.sha256(files["BOM.csv"]).hexdigest()}
            files["ti-review.json"] = json.dumps(evidence, indent=2, allow_nan=False).encode()
        files["review.json"] = json.dumps(
            {
                "audit": report,
                "design": sheet["protection"],
                "enable": "Onboard RC on VIN; J1.1 RAW, J1.2 GND",
            },
            indent=2,
        ).encode()
    with ZipFile(bundle, "x", compression=ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    with ZipFile(bundle) as archive:
        require(
            set(archive.namelist()) == set(files) and all(archive.read(k) == v for k, v in files.items()),
            "ARCHIVE",
        )
    (work / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(report, bundle.resolve())
    return bundle


def verify_tree_evidence(sheet, evidence):
    from packages.circuit_ir.protected import digest
    from packages.simulation.ti_native import LIBRARIES, combine, deck, sha, ti_eight

    require(evidence["sheetDigest"] == digest(sheet) and not evidence["productionReady"], "TI_SHEET")
    final = evidence["trials"][-1]
    r = final["result"]
    topology = sheet["request"]["topology"]
    p = sheet["protection"]["proposal"]
    single = r.get("mode") == "EIGHT"
    if single:
        require(topology == "parallel" and p["eachPF"] == 3300, "TI_EIGHT_RANGE")
    require(
        topology == r["topology"] == evidence["topology"]
        and r["model"] == "TI_TREE"
        and r["libraries"] == (ti_eight.HASHES if single else LIBRARIES),
        "TI_MODEL",
    )
    require(
        r["eachPF"] == final["eachPF"] == p["eachPF"]
        and final["code"] == p["eachCode"]
        and final["requiredPM"] in (50, 55)
        and p["minPM"] == final["minPM"] >= final["requiredPM"],
        "TI_PAIR",
    )
    passes = r["passes"]
    for key in ("rails", "supply"):
        source = ti_eight.source() if single else deck(topology, p["eachPF"], key)
        if single:
            require(
                passes[key]["appliedLibraries"] == ti_eight.HASHES
                and passes["rails"]["outputSHA256"] == passes["supply"]["outputSHA256"],
                "TI_EIGHT_BINDING",
            )
        require(
            passes[key]["netlistSHA256"] == sha(source.encode("ascii"))
            and passes[key]["circuitSHA256"] == sha(source.split(".PRINT")[0].encode("ascii"))
            and passes[key]["samples"] >= 320001,
            "TI_PROFILE",
        )
    summary = combine(passes["rails"], passes["supply"])
    require(summary["passed"] and summary.items() <= r.items() and not r["productionReady"], "TI_VERDICT")


def generate(*, ti_review=None, **request):
    sheet = plan(**request)
    if ti_review is not None:
        verify_tree_evidence(sheet, ti_review)
    name = ("PowerTree-Rails-" if sheet["kind"] == "TREE_DRAFT" else "PowerTree-TB2-") + uuid.uuid4().hex[
        :10
    ]
    project = ROOT / name
    manifest = project / (name + ".eprj3")
    require(not project.exists() and not project.is_symlink() and not project.is_junction(), "EXISTS")
    work = Path("work") / name
    work.mkdir(parents=True, exist_ok=False)
    (work / "plan.json").write_text(json.dumps(sheet, indent=2), encoding="utf8")
    print(name, flush=True)
    with _session() as sid:
        dest = _run(sid, CREATE, name=name)
        dest.update(name=name)
        (work / "target.json").write_text(json.dumps(dest))
        require(manifest.is_file() and project.resolve().parent == ROOT.resolve(), "UNEXPECTED_ROOT")
        shutil.copytree(project, work / "baseline")
        print("Blank project verified", flush=True)
        geometry = _run(
            sid,
            PLACE,
            **dest,
            parts=sheet["parts"],
            library=LIB,
            noConnects=[p for p, n in sheet["pins"].items() if n == "NC"],
        )
        (work / "geometry.json").write_text(json.dumps(geometry))
        validate(sheet, geometry["points"])
        print("Placed and checked pins", flush=True)
        require(
            _run(
                sid,
                WIRE,
                **dest,
                wires=routes(sheet, geometry["points"]),
                texts=sheet["texts"],
                nc=geometry["nc"],
            ),
            "WIRE",
        )
    finalize(project, work, dest["page"])
    return _reopen(project, work, dest, geometry, ti_review)


def _reopen(project, work, dest, geometry, ti_review=None):
    manifest = project / (project.name + ".eprj3")
    require(
        manifest.is_file()
        and project.name == dest["name"]
        and project.resolve().parent == ROOT.resolve(),
        "TARGET",
    )
    with _session(manifest) as sid:
        result = _run(sid, READ, **dest)
        (work / "preview.svg").write_text(result.pop("svg"), encoding="utf8")
        (work / "readback.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
        )
    return _deliver(project, work, result, geometry, ti_review)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("min-v", "max-v", "load-ma", "cin-uf", "ldo-ma", "boost-ma", "topology", "output-v"):
        parser.add_argument("--" + key, default=argparse.SUPPRESS)
    generate(**vars(parser.parse_args()))
