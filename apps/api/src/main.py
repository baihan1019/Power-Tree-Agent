import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
import threading
import unicodedata
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from packages.contracts import Create, DesignPolicy, FormDraft, Input, Model, Sink
from packages.contracts import DesignInput as Design
from packages.engineering import CalculationResult, inspect_buck


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def uid():
    return "id_" + uuid.uuid4().hex


def digest(x):
    return hashlib.sha256(
        unicodedata.normalize(
            "NFC", json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        ).encode()
    ).hexdigest()


def db():
    root = Path(os.getenv("PT_HOME", Path(os.getenv("LOCALAPPDATA", "work")) / "PowerTreeAgent"))
    root.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(root / "state.sqlite3", timeout=8)
    c.execute("pragma foreign_keys=on")
    if c.execute("pragma user_version").fetchone()[0] > 1:
        c.close()
        raise HTTPException(409, "NEWER_DATABASE")
    if c.execute("pragma user_version").fetchone()[0] == 0:
        c.executescript("""BEGIN IMMEDIATE;
  create table if not exists projects(id text primary key, data text, draft text);
  create table if not exists events(seq integer primary key, pid text references projects(id), data text);
  create table if not exists revisions(pid text references projects(id), rev integer, data text, primary key(pid,rev));
  create table if not exists requests(k text primary key,h text,body text);
  pragma user_version=1;
  COMMIT;""")
    return c


app = FastAPI(title="Power Tree • M3", version="1.0.0")
prefix = "/api/v1"
p = prefix + "/projects"
token = secrets.token_hex(32)


def error(code, status=422, msg=None):
    return JSONResponse(
        {
            "requestId": uid(),
            "code": code,
            "message": msg or code,
            "retryable": False,
            "currentRevision": None,
            "issues": [
                {
                    "id": uid(),
                    "code": code,
                    "level": "ERROR",
                    "verdict": "FAIL",
                    "gate": "INPUT",
                    "blocking": True,
                    "nodeId": None,
                    "edgeId": None,
                    "itemId": None,
                    "instanceId": None,
                    "cornerId": None,
                    "path": "",
                    "actual": None,
                    "criterion": None,
                    "message": msg or code,
                    "remedy": "检查输入并重新加载",
                    "evidenceIds": [],
                    "repair": None,
                }
            ],
        },
        status,
    )


@app.exception_handler(HTTPException)
async def fail(req, e):
    return error(e.detail, e.status_code)


@app.exception_handler(RequestValidationError)
async def bad(req, e):
    a = e.errors()[0]
    code = next((x for x in ["GRAPH_CYCLE", "UNIT_MISMATCH"] if x in a["msg"]), "SCHEMA_INVALID")
    return error(code, 422, str(a["loc"]) + " " + a["msg"])


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError()
    return d


@app.middleware("http")
async def guard(req: Request, call_next):
    host = req.headers.get("host", "")
    if host.split(":")[0] not in ("127.0.0.1", "localhost", "testserver"):
        return error("HOST_DENIED", 403)
    if req.url.path.endswith(("/writes", "/approvals", "/targets", "/jobs")):
        return error("OWNERSHIP_DENIED", 403)
    if req.method not in ("HEAD", "GET"):
        if req.headers.get("origin") != "http://" + host or req.headers.get("x-pt-token") != token:
            return error("ACCESS_DENIED", 403)
        if not req.headers.get("idempotency-key"):
            return error("MISSING_KEY", 428)
        try:
            json.loads(await req.body(), object_pairs_hook=unique)
        except (ValueError, RecursionError):
            return error("SCHEMA_INVALID", 400)
    return await call_next(req)


@app.post(prefix + "/buck/preview", response_model=CalculationResult)
def preview(obj: Design):
    return inspect_buck(obj)


class TreeStudy(Model):
    fields: dict[str, str]
    lock: str


class TreeExcerpt(Model):
    text: str


@app.post(prefix + "/tree/extract")
def tree_extract(obj: TreeExcerpt):
    from packages.planner.tree import parse

    try:
        return {"fields": parse(obj.text), "provider": "LOCAL_RULES"}
    except ValueError:
        return error("REQUIREMENTS_FORMAT")


@app.post(prefix + "/tree/local-model")
def tree_model(obj: TreeExcerpt):
    from http.client import HTTPException as ProtocolError

    from packages.adapters.local_planner import propose

    try:
        return propose(obj.text)
    except (OSError, ProtocolError, KeyError, TypeError, AttributeError):
        return error("LOCAL_MODEL_UNAVAILABLE", 503)
    except ValueError as exc:
        known = {
            "TIMEOUT",
            "REFUSED",
            "NON_JSON",
            "SOURCE_MISMATCH",
            "ARCHITECTURE",
            "UNAUTHORIZED_FIELD",
            "MODEL_NOT_INSTALLED",
            "REQUIREMENTS_FORMAT",
            "MODEL_RESPONSE",
            "LOCAL_MODEL_UNAVAILABLE",
        }
        return error(str(exc) if str(exc) in known else "INVALID_MODEL_RESULT")


@app.post(prefix + "/tree/study")
def tree_study(obj: TreeStudy):
    from packages.planner.tree import solve

    try:
        from packages.circuit_ir.schematic import draw

        result = solve(obj.fields, obj.lock)
        for candidate in result["candidates"]:
            candidate["schematic"] = draw(candidate)
        return result
    except ValueError as exc:
        return error(str(exc))


class NativeRequest(TreeStudy):
    revision: str
    candidate: str
    ticket: str | None = None


native_lock = threading.Lock()


def export_native(req, options):
    from packages.adapters.lceda.draft import generate

    if not native_lock.acquire(blocking=False):
        return error("EDA_BUSY", 409)
    try:
        # Persist the claim before the first side effect. Never retry an unknown write.
        key = "native:" + req.headers["idempotency-key"]
        with closing(db()) as c, c:
            if not c.execute(
                "insert or ignore into requests values(?,?,?)", (key, digest(options), "{}")
            ).rowcount:
                return error("EDA_ALREADY_REQUESTED", 409)
        bundle = generate(**options)
        return Response(
            bundle.read_bytes(),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{bundle.name}"',
                "Cache-Control": "no-store",
            },
        )
    except (RuntimeError, OSError, ValueError, KeyError, TimeoutError, subprocess.TimeoutExpired) as exc:
        import logging

        logging.getLogger(__name__).exception("Local EDA export failed")
        return error("EDA_EXPORT_FAILED", 503, type(exc).__name__)
    finally:
        native_lock.release()


joint_results = {}


@app.post(prefix + "/tree/joint")
def joint_run(obj: NativeRequest):
    from packages.healing.joint import optimize
    from packages.planner.tree import solve

    if not simulation_lock.acquire(blocking=False):
        return error("SIMULATION_BUSY", 409)
    try:
        s = solve(obj.fields, obj.lock)
        if obj.revision != s["revision"] or obj.candidate not in [c["id"] for c in s["candidates"]]:
            return error("STALE_STUDY", 409)
        report = optimize(s["fields"], obj.candidate)
        ticket = None
        if report["selected"]:
            ticket = secrets.token_hex(24)
            if len(joint_results) >= 32:
                joint_results.pop(next(iter(joint_results)))
            joint_results[ticket] = (obj.revision, obj.candidate, report["selected"])
        return {**report, "ticket": ticket}
    except ValueError as exc:
        return error(str(exc))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        return error("JOINT_UNAVAILABLE", 503, type(exc).__name__)
    finally:
        simulation_lock.release()


@app.post(prefix + "/tree/protected")
def protected_preview(obj: NativeRequest):
    from packages.circuit_ir.protected import protected
    from packages.planner.tree import solve

    try:
        study = solve(obj.fields, obj.lock)
        if study["revision"] != obj.revision or obj.candidate not in [
            c["id"] for c in study["candidates"]
        ]:
            return error("STALE_STUDY", 409)
        sheet = protected(study["fields"], obj.candidate)
        return draft_response(obj, sheet)
    except ValueError as exc:
        return error(str(exc))


@app.post(prefix + "/tree/ti")
def ti_run(obj: NativeRequest):
    return run_ti_study(obj, False)


class TiTreeRequest(NativeRequest):
    margin55: bool = False
    force: bool = False


@app.get(prefix + "/tree/ti-progress")
def ti_progress():
    from packages.simulation.ti_native import progress

    return JSONResponse({"active": progress()}, headers={"Cache-Control": "no-store"})


@app.post(prefix + "/tree/ti-tree")
def ti_tree_run(obj: TiTreeRequest):
    return run_ti_study(obj, True)


def run_ti_study(obj, tree):
    from zipfile import BadZipFile

    from packages.healing.ti import tune
    from packages.planner.tree import solve

    if not simulation_lock.acquire(blocking=False):
        return error("SIMULATION_BUSY", 409)
    try:
        study = solve(obj.fields, obj.lock)
        if study["revision"] != obj.revision or obj.candidate not in [
            c["id"] for c in study["candidates"]
        ]:
            return error("STALE_STUDY", 409)
        sheet, trials = tune(
            study["fields"],
            obj.candidate,
            tree=tree,
            margin55=tree and obj.margin55,
            force=tree and obj.force,
        )
        return {
            "trials": trials,
            "productionReady": False,
            "draft": draft_response(obj, sheet, trials if tree else None) if sheet else None,
        }
    except ValueError as exc:
        return error(str(exc))
    except (BadZipFile, OSError, KeyError, RuntimeError) as exc:
        return error("TI_UNAVAILABLE", 503, type(exc).__name__)
    finally:
        simulation_lock.release()


def draft_response(obj, sheet, trials=None):
    from packages.circuit_ir.protected import bom_csv

    try:
        key = "draft-" + secrets.token_hex(24)
        if len(joint_results) >= 32:
            joint_results.pop(next(iter(joint_results)))
        proof = (obj.revision, obj.candidate, sheet["request"]["joint_group"], digest(sheet))
        if trials:
            evidence = {
                "topology": obj.candidate,
                "revision": obj.revision,
                "sheetDigest": proof[3],
                "trials": trials,
                "productionReady": False,
            }
            proof = (*proof, evidence, digest(evidence))
        joint_results[key] = proof
        return {
            "ticket": key,
            "candidate": sheet["calculation"]["candidates"][0],
            "bomCsv": bom_csv(sheet),
            "selection": sheet["protection"]["proposal"],
            "autoEnable": sheet["protection"]["autoEnable"],
            "productionReady": False,
        }
    except ValueError as exc:
        return error(str(exc))


@app.post(prefix + "/tree/native", response_class=Response)
def native_tree(obj: NativeRequest, req: Request):
    from packages.planner.tree import solve

    try:
        study = solve(obj.fields, obj.lock)
        if study["revision"] != obj.revision:
            return error("STALE_STUDY", 409)
        chosen = next((c for c in study["candidates"] if c["id"] == obj.candidate), None)
        if not chosen or chosen["errors"] or chosen["warnings"]:
            return error("BLOCKED_CANDIDATE")
        f = study["fields"]
        if not 9 <= float(f["minV"]) <= float(f["maxV"]) <= 16:
            return error("BUCK_TEMPLATE_RANGE")
        extra = {}
        if obj.ticket is not None:
            proof = joint_results.get(obj.ticket)
            if not proof or proof[:2] != (obj.revision, obj.candidate):
                return error("JOINT_NOT_VERIFIED", 409)
            if proof[2] == "protected" or proof[2].startswith("ti_"):
                from packages.circuit_ir.rails import tree

                if len(proof) not in (4, 6) or proof[3] != digest(tree(f, obj.candidate, proof[2])):
                    return error("STALE_PROTECTED_BOM", 409)
                if len(proof) == 6:
                    if proof[5] != digest(proof[4]) or proof[4]["sheetDigest"] != proof[3]:
                        return error("STALE_TI_RESULT", 409)
                    extra["ti_review"] = proof[4]
            extra["joint_group"] = proof[2]
        return export_native(
            req,
            {
                "min_v": f["minV"],
                "max_v": f["maxV"],
                "load_ma": f["directMA"],
                "ldo_ma": f["ldoMA"],
                "boost_ma": f["boostMA"],
                "topology": chosen["id"],
                **extra,
            },
        )
    except ValueError:
        return error("INVALID_STUDY")


class VoltageRequest(Model):
    min_v: str
    max_v: str
    load_ma: str
    output_v: str


@app.post(prefix + "/tree/select")
def select_buck(obj: VoltageRequest):
    from packages.circuit_ir.native_design import plan

    try:
        s = plan(**obj.model_dump())
        return {"revision": digest(s), "choice": s["calculation"], "parts": s["parts"]}
    except ValueError as exc:
        return error(str(exc))


class VoltageExport(VoltageRequest):
    revision: str
    trial: str | None = None


simulation_lock = threading.Lock()


def run_tune(options):
    from packages.healing.voltage import optimize

    if not simulation_lock.acquire(blocking=False):
        raise HTTPException(409, "SIMULATION_BUSY")
    try:
        return optimize(options)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(503, "SIMULATION_UNAVAILABLE") from exc
    finally:
        simulation_lock.release()


@app.post(prefix + "/tree/tune")
def tune_voltage(obj: VoltageRequest):
    try:
        options = obj.model_dump()
        report = run_tune(options)
        return {**report, "trial": digest([options, report])}
    except ValueError as exc:
        return error(str(exc))


@app.post(prefix + "/tree/buck-native", response_class=Response)
def export_buck(obj: VoltageExport, req: Request):
    from packages.circuit_ir.native_design import plan

    options = obj.model_dump(exclude={"revision", "trial"})
    try:
        if digest(plan(**options)) != obj.revision:
            return error("STALE_STUDY", 409)
        if obj.trial is not None:
            report = run_tune(options)
            if not report["selectedPF"] or digest([options, report]) != obj.trial:
                return error("TUNE_NOT_VERIFIED", 409)
            options["cff_pf"] = report["selectedPF"]
        return export_native(req, options)
    except ValueError as exc:
        return error(str(exc))


@app.get(prefix + "/tree/waves")
def tree_waves():
    source = Path("docs/milestones/M5/simulation.json")
    if not source.is_file():
        return error("NO_SIMULATION", 404)
    return json.loads(source.read_bytes())


@app.post(prefix + "/buck/bom")
def bom_preview(obj: Design):
    from packages.components.service import view

    try:
        return view(obj)
    except ValueError as exc:
        return error("BOM_BLOCKED", 422, str(exc))


class Measurements(Model):
    design: Design
    readings: str


@app.post(prefix + "/buck/measurements")
def check_measurements(obj: Measurements):
    from packages.components.service import run

    try:
        return run(obj.design, revised=True, readings=obj.readings)[1]["bench"]
    except ValueError as exc:
        return error("MEASUREMENTS_BLOCKED", 422, str(exc))


@app.get(prefix + "/session")
def session():
    return JSONResponse({"token": token}, headers={"Cache-Control": "no-store"})


@app.get(prefix + "/capabilities")
def capabilities():
    from shutil import which

    return [
        {
            "id": k,
            "installed": bool(exe and which(exe)),
            "version": None,
            "connected": False,
            "verified": False,
            "checkedAt": now(),
            "actions": [],
            "reason": "仅在独立验收任务中探测",
        }
        for k, exe in [("lceda", "lceda-pro"), ("ngspice", "ngspice_con"), ("lcsc", None)]
    ]


@app.get(prefix + "/roots")
def roots():
    return []


resources = {
    "policy_m1": ("DesignPolicy", DesignPolicy().model_dump()),
    "plan_m1": (
        "TestPlan",
        {
            "id": "plan_m1",
            "version": "1.0.0",
            "referenceIds": [],
            "scenarios": [
                {
                    "id": "sc_sweep",
                    "kind": "STATIC",
                    "stageIds": ["n_buck"],
                    "cornerIds": [],
                    "stimulus": {},
                    "windows": [],
                    "probes": [],
                    "duration": None,
                    "maxStep": None,
                    "seed": None,
                }
            ],
        },
    ),
}


@app.get(prefix + "/library")
def library():
    def ref(k):
        kind, obj = resources[k]
        return {"kind": kind, "id": k, "hash": digest(obj)}

    return {
        "engineVersion": "0.1.0",
        "profiles": [],
        "policies": [ref("policy_m1")],
        "plans": [ref("plan_m1")],
        "providers": [],
        "defaultPlanId": "plan_m1",
        "defaultPolicyId": "policy_m1",
    }


@app.get(prefix + "/library/{rid}")
def resource(rid: str):
    if rid not in resources:
        raise HTTPException(404, "NOT_FOUND")
    kind, obj = resources[rid]
    return {
        "kind": kind,
        "id": rid,
        "schemaVersion": "1.0.0",
        "projectId": "library",
        "revision": 1,
        "createdAt": "2026-12-26T00:00:00.000Z",
        "producer": "m1",
        "inputs": [],
        "payloadHash": digest(obj),
        "payload": obj,
    }


@app.get(p)
def projects():
    with closing(db()) as c:
        return {
            "items": [
                json.loads(r[0])
                for r in c.execute(
                    "select data from projects order by json_extract(data,'$.updatedAt') desc"
                )
            ],
            "nextCursor": None,
        }


def get(c, pid):
    r = c.execute("select data,draft from projects where id=?", (pid,)).fetchone()
    if not r:
        raise HTTPException(404, "NOT_FOUND")
    return json.loads(r[0]), json.loads(r[1] or "null")


def write(req, obj, pid=None):
    data = obj.model_dump(by_alias=True)
    key = req.url.path + ":" + req.headers["idempotency-key"]
    h = digest(data)
    with closing(db()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        old = c.execute("select h,body from requests where k=?", (key,)).fetchone()
        if old:
            if old[0] != h:
                raise HTTPException(409, "IDEMPOTENCY_CONFLICT")
            return json.loads(old[1])
        if pid is None:
            pid = uid()
            project = {
                "id": pid,
                "name": obj.name,
                "revision": 1,
                "phase": "DRAFT",
                "health": "OK",
                "designId": None,
                "reportId": None,
                "latest": {},
                "updatedAt": now(),
            }
            c.execute("insert into projects values(?,?,null)", (pid, json.dumps(project)))
            result = project
        else:
            project, draft = get(c, pid)
            rev = project["revision"]
            if "if-match" not in req.headers and not (
                isinstance(obj, FormDraft) and not draft and req.headers.get("if-none-match") == "*"
            ):
                raise HTTPException(428, "PRECONDITION_REQUIRED")
            if isinstance(obj, FormDraft):
                v = draft["draftRev"] if draft else 0
                if (
                    obj.draftRev != max(v, 1)
                    or obj.baseRevision != rev
                    or (
                        req.headers.get("if-match") != f'"d{v}"'
                        if v
                        else req.headers.get("if-none-match") != "*"
                    )
                ):
                    raise HTTPException(412, "REVISION_CONFLICT")
                result = dict(data, draftRev=v + 1)
                c.execute("update projects set draft=? where id=?", (json.dumps(result), pid))
            else:
                if req.headers.get("if-match") != f'"r{rev}"':
                    raise HTTPException(412, "REVISION_CONFLICT")
                if sorted(n.loadId for n in obj.tree.nodes if isinstance(n, Sink)) != sorted(
                    l.id for l in obj.requirements.loads
                ) or any(
                    n.sourceId != obj.requirements.source.id
                    for n in obj.tree.nodes
                    if isinstance(n, Input)
                ):
                    raise HTTPException(422, "REFERENCE_INVALID")
                doc = {
                    "schemaVersion": "1.0.0",
                    "id": uid(),
                    "kind": "DesignInput",
                    "projectId": pid,
                    "revision": rev + 1,
                    "createdAt": now(),
                    "producer": "m1",
                    "inputs": [],
                    "payloadHash": h,
                    "payload": data,
                }
                project.update(revision=rev + 1, designId=doc["id"], updatedAt=now())
                project["latest"] = {"DesignInput": {"id": doc["id"], "hash": h, "kind": "DesignInput"}}
                c.execute("insert into revisions values(?,?,?)", (pid, rev + 1, json.dumps(doc)))
                c.execute("update projects set data=?,draft=null where id=?", (json.dumps(project), pid))
                result = project
        c.execute("insert into requests values(?,?,?)", (key, h, json.dumps(result)))
        c.execute(
            "insert into events(pid,data) values(?,?)",
            (
                pid,
                json.dumps(
                    {
                        "projectId": pid,
                        "revision": project["revision"],
                        "at": now(),
                        "type": "project.changed",
                        "jobId": None,
                        "state": None,
                        "step": None,
                        "progress": None,
                        "artifact": None,
                        "error": None,
                    }
                ),
            ),
        )
        return result


@app.post(p, status_code=201)
def create(req: Request, obj: Create):
    return write(req, obj)


@app.get(p + "/{pid}")
def project(pid: str, response: Response):
    with closing(db()) as c:
        value = get(c, pid)[0]
        response.headers["ETag"] = f'"r{value["revision"]}"'
        return value


@app.get(p + "/{pid}/draft")
def draft(pid: str, response: Response):
    with closing(db()) as c:
        value = get(c, pid)[1]
        if not value:
            return Response(status_code=204)
        response.headers["ETag"] = f'"d{value["draftRev"]}"'
        return value


@app.put(p + "/{pid}/draft")
def put_draft(pid: str, obj: FormDraft, req: Request):
    return write(req, obj, pid)


@app.put(p + "/{pid}/design")
def design(pid: str, obj: Design, req: Request):
    return write(req, obj, pid)


@app.get(p + "/{pid}/design")
def read(pid: str, response: Response):
    with closing(db()) as c:
        response.headers["ETag"] = f'"r{get(c, pid)[0]["revision"]}"'
        r = c.execute(
            "select data from revisions where pid=? and rev=?", (pid, get(c, pid)[0]["revision"])
        ).fetchone()
        return json.loads(r[0]) if r else Response(status_code=204)


@app.get(p + "/{pid}/events")
def events(pid: str, req: Request):
    import asyncio

    with closing(db()) as c:
        get(c, pid)
    if not req.headers.get("last-event-id", "0").isdigit():
        raise HTTPException(400, "SCHEMA_INVALID")

    async def stream():
        seq = int(req.headers.get("last-event-id", 0))
        while True:
            with closing(db()) as c:
                rows = c.execute(
                    "select seq,data from events where pid=? and seq>? order by seq", (pid, seq)
                ).fetchall()
            for seq, s in rows:
                yield f"id: {seq}\nevent: project.changed\ndata: {json.dumps(dict(json.loads(s), seq=seq))}\n\n"
            yield ": heartbeat\n\n"
            await asyncio.sleep(3)

    return StreamingResponse(stream(), media_type="text/event-stream")


if Path("apps/web/dist").exists():
    app.mount("/", StaticFiles(directory="apps/web/dist", html=True))
