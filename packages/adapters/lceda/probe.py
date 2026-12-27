"""Fixed read-only M1 probe. No shell, arbitrary code, project or user session input."""

import json
import shutil
import subprocess
from datetime import UTC, datetime

from packages.guardrails.policy import authorize
from scripts.doctor import save

QUERY = """const matches=await eda.lib_Device.getByLcscIds('C191884',undefined,true);
let out=[];
for(const x of matches){
 const d=await eda.lib_Device.get(x.uuid,x.libraryUuid);
 const s=d.symbol||x.symbol;
 const g=await eda.lib_Symbol.getGeometry(s.uuid,s.libraryUuid);
 out.push({name:d.name,symbol:s.uuid,pins:g.pins.map(p=>[p.pinNumber,p.pinName])});
}
return out"""


def probe():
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

    d = cli("doctor")
    if not d["connected"] or not d["versionMatch"] or not d["bridgeVersion"].startswith("4.1.126."):
        raise RuntimeError("Verify local client and bridge")
    before = {x["sessionId"] for x in cli("session", "list")}
    sid = cli("open", "--headless", "true")["sessionId"]
    if sid in before:
        raise RuntimeError("Unexpected session reuse")
    try:
        result = cli("invoke", "--session", sid, "--code", QUERY)
    finally:
        closed = cli("session", "close", "--session", sid, "--destroy")
    if closed["status"] != "closed":
        raise RuntimeError("Session close not verified")
    ok = (
        len(result) == 1
        and result[0]["name"] == "TPS54202DDCR"
        and dict(result[0]["pins"])
        == {"1": "GND", "2": "SW", "3": "VIN", "4": "FB", "5": "EN", "6": "BOOT"}
    )
    save(
        "eda-readback.json",
        {
            "ok": ok,
            "lcscId": "C191884",
            "version": d["bridgeVersion"],
            "sessionClosed": True,
            "at": datetime.now(UTC).isoformat(),
            "value": result,
        },
    )
    if not ok:
        raise RuntimeError("Unexpected symbol mapping")


if __name__ == "__main__":
    probe()
