"""Execute a fixed, two-pass TI tree study. No user-supplied file paths or netlists."""

import hashlib
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import BadZipFile

from packages.simulation import pspice, ti_cache, ti_eight, ti_trace
from packages.simulation.ti_tree import LIBRARIES, PARTS, deck, prepare


def sha(data):
    return hashlib.sha256(data).hexdigest()


def measure(root, profile, source):
    output = root / "startup.out"
    metrics = {"rails": ti_trace.rails, "supply": ti_trace.supply, "eight": ti_eight.measure}[profile](
        output
    )
    return metrics | {
        "netlistSHA256": sha(source.encode("ascii")),
        "outputSHA256": sha(output.read_bytes()),
    }


def solve(exe, topology, pf, profile):
    started = perf_counter()
    single = profile == "eight"
    if single and (topology != "parallel" or pf != 3300):
        raise ValueError("TI_EIGHT_RANGE")
    source = ti_eight.source() if single else deck(topology, pf, profile)
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        if single:
            ti_eight.prepare(root)
            paths = list(ti_eight.HASHES)
        else:
            prepare(root)
            paths = ["TPS54202_TRANS.LIB", *(name + ".lib" for name in PARTS)]
        hashes = {name: sha((root / name).read_bytes()) for name in paths}
        cir = root / "startup.cir"
        cir.write_text(source, "ascii")
        startup = None
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
        args = (
            [exe, "/r", "/e", cir.name]
            if Path(exe).name.lower() == "pspice.exe"
            else [exe, "-r", str(cir)]
        )
        # Four simultaneous TI device models can exceed an hour on a busy desktop.
        ready = perf_counter()
        pspice.execute(args, root, startup, timeout_s=10800)
        solved = perf_counter()
        if cir.read_text("ascii") != source or any(
            sha((root / name).read_bytes()) != hashes[name] for name in paths
        ):
            raise ValueError("TI_FILES_CHANGED")
        metrics = measure(root, profile, source)
        return metrics | {
            "timingSeconds": {
                "setup": ready - started,
                "solver": solved - ready,
                "readback": perf_counter() - solved,
            },
            "appliedLibraries": hashes,
            "circuitSHA256": sha(source.split(".PRINT")[0].encode("ascii")),
        }


def combine(first, second):
    if (
        first["appliedLibraries"] != second["appliedLibraries"]
        or first["circuitSHA256"] != second["circuitSHA256"]
    ):
        raise ValueError("TI_PAIR_DRIFT")
    errors = first["errors"] + second["errors"]
    return dict(
        simulation="COMPLETED",
        passed=not errors,
        errors=errors,
        **{k: first[k] for k in ("rails", "peakL2A")},
        **{k: second[k] for k in ("peakL1A", "inputPeakA", "enCrossingMS")},
    )


_active = None


def progress():
    return _active


def run_tree(topology, pf, *, force=False):
    global _active
    owner = False
    started = perf_counter()
    exe = pspice.find_cli()
    result = {
        "backend": "PSpice",
        "model": "TI_TREE",
        "topology": topology,
        "inputV": 12,
        "eachPF": pf,
        "libraries": LIBRARIES,
        "simulation": "NOT_RUN",
        "passed": False,
        "productionReady": False,
        "passes": {},
    }
    if not exe:
        return result | {"reason": "PSPICE_NOT_FOUND"}
    result["engine"] = Path(exe).name
    passes = result["passes"]
    profile = "prepare"
    try:
        with ti_cache.exclusive():
            owner = True
            _active = {"topology": topology, "eachPF": pf, "phase": "prepare"}
            cache = ti_cache.Cache(exe, topology, pf, force)
            result.update(cacheKey=cache.identity, cacheState=cache.status)
            if cache.single:
                result.update(mode="EIGHT", libraries=ti_eight.HASHES)
            else:
                result["mode"] = "DUAL"
            for profile in cache.sources:
                _active = {
                    "topology": topology,
                    "eachPF": pf,
                    "phase": profile,
                    "completed": {k: v["origin"] for k, v in passes.items()},
                }
                record = cache.stage(profile, lambda name=profile: solve(exe, topology, pf, name))
                if cache.single:
                    for kind in ("rails", "supply"):
                        passes[kind] = {
                            k: v for k, v in record.items() if k not in ("rails", "supply")
                        } | record[kind]
                else:
                    passes[profile] = record
            if ti_cache.environment(exe) != cache.env:
                cache.entries.clear()
                cache.save()
                raise ValueError("TI_ENGINE_CHANGED")
            hits = sum(p["origin"] == "CACHE" for p in passes.values())
            result.update(
                origin=("LIVE", "RESUMED", "CACHE")[hits], elapsedSeconds=perf_counter() - started
            )
            return result | combine(passes["rails"], passes["supply"])
    except (ValueError, RuntimeError, KeyError, BadZipFile, OSError, subprocess.TimeoutExpired) as exc:
        reason = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith(("TI_", "PSPICE_", "UNREVIEWED_"))
            else type(exc).__name__
        )
        return result | {"simulation": "FAILED", "reason": reason, "failedProfile": profile}
    finally:
        if owner:
            _active = None
