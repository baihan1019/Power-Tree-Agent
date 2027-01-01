"""Machine-local cache of completed, parsed measurements. No import from shared reports."""

import hashlib
import hmac
import json
import os
import secrets
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from packages.simulation import ti_eight, ti_trace
from packages.simulation.ti_tree import LIBRARIES, PROBES, deck, prepare


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def file_id(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def environment(exe):
    binary = Path(exe).resolve(strict=True)
    folder = binary.parent
    files = {binary}
    for pattern in ("SimSrvr.exe", "orPSpice*.dll", "orSimSrvr*.dll", "PSpice.ini"):
        files.update(folder.glob(pattern))
    if os.getenv("CDS_HOME"):
        files.update((Path(os.environ["CDS_HOME"]) / "cdssetup").glob("OrCAD_PSpice*/*/PSpice.ini"))
    return digest(encode({str(f): file_id(f) for f in files}))


def root():
    home = Path(os.getenv("PT_HOME", Path(os.getenv("LOCALAPPDATA", "work")) / "PowerTreeAgent"))
    path = home / "ti-cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def exclusive():
    # Kernel releases the one-byte lock even after an interrupted CLI invocation.
    with (root() / "run.lock").open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("TI_ENGINE_BUSY") from exc
        yield


def key(folder):
    path = folder / "integrity.key"
    if not path.exists():
        with path.open("xb") as f:
            f.write(secrets.token_bytes(32))
        if os.name != "nt":
            path.chmod(0o600)
    data = path.read_bytes()
    if len(data) != 32:
        raise ValueError("TI_CACHE_KEY")
    return data


class Cache:
    def __init__(self, exe, topology, pf, force):
        self.path = root()
        self.key = key(self.path)
        self.exe = exe
        self.env = environment(exe)
        self.single = ti_eight.available(exe, topology, pf)
        if self.single:
            self.applied = ti_eight.HASHES
            self.sources = {"eight": ti_eight.source()}
        else:
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                prepare(folder)
                self.applied = {f.name: file_id(f) for f in folder.iterdir()}
            self.sources = {p: deck(topology, pf, p) for p in PROBES}
        self.identity = digest(
            encode(
                {
                    "schema": 1,
                    "engine": self.env,
                    "libraries": self.applied if self.single else LIBRARIES,
                    "eight": file_id(Path(ti_eight.__file__)) if self.single else None,
                    "applied": self.applied,
                    "netlists": self.sources,
                    "topology": topology,
                    "pf": pf,
                    "analysis": file_id(Path(ti_trace.__file__)),
                    "runner": file_id(Path(__file__).with_name("ti_native.py")),
                }
            )
        )
        self.target = self.path / (self.identity + ".json")
        self.entries = {}
        self.status = "MISS"
        if force:
            self.status = "FORCED"
            self.save()
        elif self.target.is_file():
            self.load()

    def valid(self, profile, metrics):
        source = self.sources[profile]
        return (
            metrics["netlistSHA256"] == digest(source.encode("ascii"))
            and metrics["appliedLibraries"] == self.applied
            and metrics["circuitSHA256"] == digest(source.split(".PRINT")[0].encode("ascii"))
            and metrics["samples"] >= 320001
            and len(metrics["outputSHA256"]) == 64
        )

    def load(self):
        try:
            if self.target.stat().st_size > 131072:
                raise ValueError("size")
            record = json.loads(self.target.read_bytes())
            payload = record["payload"]
            if not hmac.compare_digest(
                record["tag"], hmac.digest(self.key, encode(payload), "sha256").hex()
            ):
                raise ValueError("integrity")
            if payload["identity"] != self.identity or any(
                not self.valid(k, v["metrics"]) for k, v in payload["entries"].items()
            ):
                raise ValueError("identity")
            self.entries = payload["entries"]
            self.status = (
                "COMPLETE"
                if len(self.entries) == len(self.sources)
                else "PARTIAL"
                if self.entries
                else "MISS"
            )
        except (KeyError, ValueError, TypeError, AttributeError, OSError):
            self.status = "INVALID"

    def save(self):
        payload = {"identity": self.identity, "entries": self.entries}
        record = {"tag": hmac.digest(self.key, encode(payload), "sha256").hex(), "payload": payload}
        tmp = self.path / (secrets.token_hex(16) + ".part")
        with tmp.open("xb") as f:
            f.write(encode(record))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.target)

    def stage(self, profile, execute):
        start = perf_counter()
        hit = profile in self.entries
        if not hit:
            metrics = execute()
            if environment(self.exe) != self.env:
                raise ValueError("TI_ENGINE_CHANGED")
            if not self.valid(profile, metrics):
                raise ValueError("TI_CACHE_DRIFT")
            self.entries[profile] = {"metrics": metrics, "completedAt": datetime.now(UTC).isoformat()}
            self.save()
        entry = self.entries[profile]
        return entry["metrics"] | {
            "origin": "CACHE" if hit else "LIVE",
            "completedAt": entry["completedAt"],
            "elapsedSeconds": perf_counter() - start,
        }
