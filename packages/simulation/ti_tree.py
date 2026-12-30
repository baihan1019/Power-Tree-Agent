"""PSpice transient bench for the protected three-rail reference boards."""

import hashlib
import re
from pathlib import Path
from zipfile import ZipFile

from packages.simulation.chips import MODELS
from packages.simulation.official import SHA, library
from packages.simulation.pspice import render
from packages.simulation.step_bench import auto_circuit

PARTS = {**MODELS, "slvmcb4a": "59b09d939d593a8f07c4dc0d97006103acebed38b4fa8ff3be8814a813e13dee"}


def private_helpers(data, name):
    # Keep chip entry points; avoid .LIB resolution picking another chip's helper.
    names = re.findall(rb"(?im)^\.subckt\s+(\S+)", data)
    if not names or b"**$ENCRYPTED" in data.upper():
        raise ValueError("TI_LIBRARY_FORMAT")
    for helper in names[1:]:
        data = re.sub(rb"(?i)\b" + re.escape(helper) + rb"\b", name.encode("ascii") + b"_" + helper, data)
    return data


def prepare(folder):
    (folder / "TPS54202_TRANS.LIB").write_bytes(library())
    for name, sha in PARTS.items():
        with ZipFile(Path("work/ti") / (name + ".zip")) as archive:
            (item,) = [i for i in archive.infolist() if i.filename.lower().endswith(".lib")]
            if item.file_size > 500000:
                raise ValueError("MODEL_SIZE")
            data = archive.read(item)
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("TI_MODEL_DRIFT")
        (folder / (name + ".lib")).write_bytes(private_helpers(data, name))


LIBRARIES = {"slvmbj5c": SHA, **PARTS}
PROBES = {"rails": "V([out]) V([v33]) V([v12]) I(L2)", "supply": "I(L1) I(Vsource) V([vin]) V([en])"}


def deck(topology, each_pf=3300, profile="rails"):
    if profile not in PROBES:
        raise ValueError("TI_TREE_PROFILE")
    if topology not in ("parallel", "cascade"):
        raise ValueError("TI_TREE_RANGE")
    feed = "v33" if topology == "cascade" else "out"
    r33, r12, i33, i12 = (
        ("275", "4000", ".048", ".012") if topology == "cascade" else ("137.5", "3000", ".096", ".016")
    )
    base = render(auto_circuit(each_pf))
    input_stage = """Vsource raw 0 PWL(0 0 100u 12)
.LIB slvmcb4a.lib
.LIB sbvm831.lib
.LIB slim251a.lib
X4 dvdt uvlo flt 0 0 ilm vin raw raw TPS259570_TRANS
Rflt flt 0 1T
Rnc nc 0 1T
C17 raw 0 100n
R7 raw uvlo 100k
R8 uvlo 0 22k
R9 ilm 0 1780
C18 dvdt 0 3300p
C19 dvdt 0 300p
C20 dvdt 0 300p"""
    base = base.replace(base.splitlines()[0], f"Power Tree TI {topology} 12V").replace(
        base.splitlines()[2], input_stage
    )
    branches = f"""X2 out 0 out v33 nc TLV75533P_TRANS
C7 out 0 1u
C8 v33 0 4.7u
R33 v33 0 {r33}
I33 v33 0 PWL(0 0 14.2m 0 14.21m {i33} 15m {i33} 15.01m 0)
X3 {feed} fb2 sw2 {feed} 0 TPS61040_TRANS
C9 {feed} 0 4.7u
L2 {feed} lx2 22u
Rd2 lx2 sw2 .24
R6 sw2 sn 22
C12 sn 0 1n
D1 sw2 v12 ss
.model ss D(Is=1u Rs=.1)
C10 v12 0 10u
R4 v12 fb2 100k
R5 fb2 0 11.5k
C11 v12 fb2 10p
Rout v12 0 {r12}
I12 v12 0 PWL(0 0 14.2m 0 14.21m {i12} 15m {i12} 15.01m 0)"""
    if (
        not base.splitlines()[2].startswith("Vsource raw")
        or "Vinput " in base
        or base.count(".TRAN ") != 1
        or base.count("V([out]) V([sw]) I(L1) V([en])") != 1
    ):
        raise ValueError("TI_TREE_DRIFT")
    return base.replace(".TRAN ", branches + "\n.TRAN ").replace(
        "V([out]) V([sw]) I(L1) V([en])", PROBES[profile]
    )
