"""Local TI PSpice model bench. Model archives never leave work/ti."""

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

MODELS = {
    "slim251a": "8c5f83819975515f198e1d48bc152c2c668f57d6c2e4c1729efa87a9f22e496e",
    "sbvm831": "965b1877f574dab28e6e0a3ee9098a75325cf104ddf7cd103fc6307c2a918d34",
}
OPTIONS = ".options method=gear reltol=.005 trtol=20 chgtol=1e-12 abstol=1e-8 cshunt=1e-13"


def prepare(root):
    for model, digest in MODELS.items():
        with ZipFile(Path("work/ti") / (model + ".zip")) as z:
            (lib,) = [i for i in z.infolist() if i.filename.lower().endswith(".lib")]
            if lib.file_size > 500000:
                raise ValueError("MODEL_SIZE")
            data = z.read(lib)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("MODEL_DRIFT")
        s = data.decode("latin1").replace("PARAMS: PARAMS:", "PARAMS:")
        if model == "sbvm831":
            for name in re.findall(r"(?im)^\.subckt\s+(\S+)", s)[1:]:
                s = re.sub(r"(?i)\b" + re.escape(name) + r"\b", "ldo_" + name, s)
        (root / (model + ".inc")).write_text(s, encoding="latin1", newline="")


def _simulate(deck, measures, *, timeout=180):
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        raise RuntimeError("NO_SIMULATOR")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(root)
        (root / "deck.cir").write_text(deck, encoding="ascii")
        commands = "\n".join(f"meas tran {k} {v}" for k, v in measures.items())
        if " i(Vsrc) v(vin) @cout[i]" in deck:
            # Observe PWM input power after solving. No controlled-source feedback.
            commands = (
                "let supply = i(vsrc) - i(l1)*v(sw1)/(v(vin)+1e-9)\nlet banki = @cout[i]\n" + commands
            )
        (root / "run.cir").write_text(
            "runner\n.control\nset num_threads=1\nset ngbehavior=ps\nsource deck.cir\nrun\n"
            + commands
            + "\nquit\n.endc\n.end\n",
            encoding="ascii",
        )
        proc = subprocess.run(
            [exe, "-n", "-b", "-o", "log", "run.cir"],
            cwd=root,
            env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
            timeout=timeout,
            capture_output=True,
            check=False,
        )
        log = (root / "log").read_text(errors="replace")
        if proc.returncode or re.search(
            "aborted|fatal|error:|failed!|timestep too small|redefinition", log, re.IGNORECASE
        ):
            raise RuntimeError("CHIP_NONCONVERGENCE")
        result = {}
        for key in measures:
            hits = re.findall(r"(?m)^" + key + r"\s*=\s*([-+.0-9eE]+)", log)
            if len(hits) != 1 or not math.isfinite(float(hits[0])):
                raise RuntimeError("INVALID_MEASUREMENT")
            result[key] = float(hits[0])
        return result


def bench():
    deck = (
        """TI branch bench
.include slim251a.inc
.include sbvm831.inc
V1 v5 0 pwl(0 0 100u 5)
X2 v5 0 v5 v33 nc TLV75533P_TRANS
C8 v33 0 1u
Rload v33 0 30
X3 v5 fb sw v5 0 TPS61040_TRANS
L2 v5 lx 10u
Rd lx sw .12
D1 sw out ss
.model ss D(Is=1u Rs=.1)
C10 out 0 10u
R4 out fb 100k
R5 fb 0 11.5k
C11 out fb 10p
Rl out 0 600
"""
        + OPTIONS
        + "\n.save v(out) v(sw) v(v33)\n.tran 60n 1.3m\n.end\n"
    )
    r = _simulate(
        deck,
        {
            "last": "find v(out) at=1.29m",
            "ldo": "avg v(v33) from=1m to=1.29m",
            "hi": "max v(sw) from=1m to=1.29m",
            "lo": "min v(sw) from=1m to=1.29m",
            "period": "trig v(sw) val=7 rise=1 td=1m targ v(sw) val=7 rise=2 td=1m",
        },
    )
    if not (
        r["lo"] < 1
        and r["hi"] > 11
        and r["period"] > 0
        and 11.4 < r["last"] < 12.6
        and 3.135 < r["ldo"] < 3.465
    ):
        raise ValueError("CHIP_BENCH_FAILED")
    return {"models": MODELS, "metrics": r, "productionReady": False}


if __name__ == "__main__":
    print(json.dumps(bench(), indent=2))
