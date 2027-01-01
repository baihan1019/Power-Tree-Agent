"""Validated TI catalog profile: one transient job, two native PRINT tables."""

import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from packages.simulation import ti_trace
from packages.simulation.ti_tree import PROBES, deck

NETLIST = "49aca3992b080cdd110caa1ced8060cc22c44bc76a1c74bb29be24117f36a3b3"
BINARIES = {
    "pspice.exe": "0c89481b82235a42e815db106a8cd0f756fcf5baacd70bd843dc0e8d51019b31",
    "SimSrvr.exe": "603d38b95ddc2048a8c3df0bea3382d8470bf75560406206d4d626cacf5ad29d",
    "orPSpiceSolver864.dll": "a72a821208497f252c322e6ef7afd05a361f2f69a3c1635adbca65ef2057a9b7",
}
FILES = {
    "sbvm831.lib": "TLV75533P_TRANS.lib",
    "slim251a.lib": "tps61040_trans.lib",
    "slvmcb4a.lib": "TPS259570_TRANS.LIB",
}
HASHES = {
    "TLV75533P_TRANS.lib": "356c613b58d4d6ee209463546fdc8a5a44419f9457818d9f5bd244d9a34ca51f",
    "TLV75533P_TRANS.libsig": "77a7a135a04ea5ecedc1fe954f6193ac2475f0cb04830af084a9749e3c6e521c",
    "TPS259570_TRANS.LIB": "59b09d939d593a8f07c4dc0d97006103acebed38b4fa8ff3be8814a813e13dee",
    "TPS259570_TRANS.LIBsig": "9914e6547e8761fdac5ded78a2cc866304f965ab5b2b14f0e8ea3b97966e20cc",
    "TPS54202_TRANS.LIB": "2410b7f6f64162ffe6c3ca94565396870aa55e4cafbeccd2382bc2471d933d3d",
    "TPS54202_TRANS.LIBsig": "52e3b656bba252af7afa22cf5a69c043c25ffda86210cdd2f8e6df04db1b7114",
    "tps61040_trans.lib": "8257692e1c1ffdc1da32f12d25112fa7c0013c3a7545c5306bce6dcc19335f52",
    "tps61040_trans.libsig": "9aeeedad9374ba73691ad02cc22c82599398266ef8c2e6bf2c2ea5d6afb584c1",
}


def source():
    s = deck("parallel").replace(".END\n", ".PRINT TRAN " + PROBES["supply"] + "\n.END\n")
    for old, new in FILES.items():
        s = s.replace(".LIB " + old, ".LIB " + new)
    if hashlib.sha256(s.encode("ascii")).hexdigest() != NETLIST:
        raise ValueError("TI_EIGHT_DRIFT")
    return s


def prepare(folder=None):
    lib = Path(os.getenv("CDS_HOME", "C:/cds_spb_home")) / "cdssetup/pspTILibDir"
    for name, expected in HASHES.items():
        data = (lib / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("TI_CATALOG_CHANGED")
        if folder is not None:
            (folder / name).write_bytes(data)


def available(exe, topology, pf):
    path = Path(exe)
    if topology != "parallel" or pf != 3300 or path.name.lower() != "pspice.exe" or os.name != "nt":
        return False
    try:
        source()
        prepare()
        for name, expected in BINARIES.items():
            with (path.parent / name).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    return False
        return True
    except (OSError, ValueError):
        return False


def tables(output):
    if output.stat().st_size > 64 * 1024**2:
        raise ValueError("TI_TREE_OUTPUT")
    data = output.read_bytes()
    if ti_trace.FAIL.search(data.decode("latin1")) or data.count(b"JOB CONCLUDED") != 1:
        raise ValueError("TI_EIGHT_SOLVER")
    headers = list(re.finditer(rb"(?m)^[ \t]*TIME[ \t]+[^\r\n]+", data))
    if len(headers) != 2 or data.index(b"JOB CONCLUDED") < headers[1].end():
        raise ValueError("TI_EIGHT_TABLES")
    cut = data.rfind(b"\x0c", headers[0].end(), headers[1].start())
    if cut < 0:
        raise ValueError("TI_EIGHT_TABLES")
    suffix = data[data.index(b"JOB CONCLUDED") :]
    return data[headers[0].start() : cut] + suffix, data[headers[1].start() :]


def measure(output):
    first, second = tables(output)
    with TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "rails", Path(tmp) / "supply"
        a.write_bytes(first)
        b.write_bytes(second)
        rails, supply = ti_trace.rails(a), ti_trace.supply(b)
        if rails["samples"] != supply["samples"]:
            raise ValueError("TI_EIGHT_COUNT")
        return {"rails": rails, "supply": supply, "samples": rails["samples"]}
