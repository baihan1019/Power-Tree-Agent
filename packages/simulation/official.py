"""Generate a local PSpice-native bench, preserving TI's original library bytes."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

SHA = "2410b7f6f64162ffe6c3ca94565396870aa55e4cafbeccd2382bc2471d933d3d"
PINS = b".SUBCKT TPS54202_TRANS GND PH VIN VSENSE EN BOOT"
DECK = """TPS54202 cold start 12 V to 5 V, 800 mA nominal
.LIB TPS54202_TRANS.LIB
Vinput vin 0 PWL(0 0 100u 12)
Cin vin 0 22u
Xbuck 0 sw vin fb en boot TPS54202_TRANS PARAMS: STEADY_STATE=0
Ren en 0 1T
Cboot boot sw 100n
L1 sw lx 47u
Rdcr lx out 80m
Cout out 0 44u
Rtop out fb 103.4k
Rbottom fb 0 14k
Cff out fb 78p
Rload out 0 6.25
.TRAN 50n 8m 0 50n
.PROBE V(out) V(sw) I(L1)
.END
"""


def verify(data):
    if hashlib.sha256(data).hexdigest() != SHA or PINS not in data:
        raise ValueError("UNREVIEWED_TPS54202")
    return {
        "model": "SLVMBJ5C",
        "sha256": SHA,
        "encryptedMarker": b"**$ENCRYPTED_LIB" in data,
        "backend": "PSpice",
        "simulation": "NOT_RUN",
        "productionReady": False,
    }


def library():
    with ZipFile("work/ti/slvmbj5c.zip") as z:
        info = z.getinfo("TPS54202_PSPICE_TRANS/TPS54202_TRANS.LIB")
        if info.file_size > 500000:
            raise ValueError("MODEL_SIZE")
        data = z.read(info)
    verify(data)
    return data


def export():
    data = library()
    report = verify(data)
    path = Path("outputs/TPS54202-PSpice.zip")
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "x") as z:
        z.writestr("TPS54202_TRANS.LIB", data)
        z.writestr("startup.cir", DECK)
        z.writestr("status.json", json.dumps(report, indent=2))
    with ZipFile(path) as z:
        verify(z.read("TPS54202_TRANS.LIB"))
    return report


if __name__ == "__main__":
    print(json.dumps(export(), indent=2))
