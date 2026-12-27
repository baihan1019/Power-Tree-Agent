import csv
import io
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from packages.adapters.lceda.bind import bind
from packages.adapters.lcsc.catalog import Offer, Spec, Throttled, offline, query
from packages.components.procurement import export_csv, procurement, safe
from packages.components.resolve import resolve
from packages.components.service import inputs, run
from packages.contracts import DesignInput, PartLock

NOW = datetime(2026, 12, 27, 4, tzinfo=UTC)


@pytest.fixture
def case():
    return (DesignInput.model_validate_json(Path("examples/tb2.json").read_bytes()), *inputs())


def offer(part, count):
    return Offer(
        id="o_1",
        part=part,
        channel="LCSC",
        region="CN",
        capturedAt=NOW.isoformat(),
        expiresAt=(NOW + timedelta(hours=1)).isoformat(),
        inStock=count,
        moq=5,
        multiple=4,
        currency="CNY",
        tiers=[{"minQty": 1, "unitPrice": "1.5"}, {"minQty": 8, "unitPrice": "1.200625"}],
        smt="UNKNOWN",
        evidenceId="ev_c191884",
    )


def test_quantity_ttl():
    snap, data = run()
    p = snap.products[2]
    snap.source = "LIVE"
    p.offers = [offer(p.part, 7)]
    items = data["selection"]["items"]

    def order(t=NOW, live=True):
        return next(r for r in procurement(items, snap, 3, t, live) if r["lcscId"] == p.part.lcscId)

    row = order()
    assert (row["requiredQty"], row["orderQty"], row["stock"], row["subtotal"]) == (6, 8, "SHORT", "9.60")
    p.offers[0].inStock = 8
    assert order()["stock"] == "IN_STOCK"
    assert order(NOW + timedelta(hours=1))["stock"] == "STALE"
    assert order(live=False)["stock"] == "UNKNOWN"
    snap = offline(snap.model_dump_json())
    assert order()["stock"] == "UNKNOWN"
    snap.products[2].offers[0].region = "US"
    assert order()["orderQty"] is None


@pytest.mark.parametrize(
    "fault", ["none", "multi", "pin", "pad", "suffix", "package", "brand", "geometry"]
)
def test_mapping(case, fault):
    _, _, _, s, rows, ref = case
    row = rows[0]
    x = row["list"][0]
    if fault == "multi":
        row["list"].append(deepcopy(x))
    elif fault == "none":
        row["list"] = []
    elif fault == "pin":
        x["pins"][2][1] = "SW"
    elif fault == "pad":
        x["pads"][0]["padNumber"] = "2"
    elif fault == "suffix":
        x["mpn"] = "TPS54202DDC"
    elif fault == "package":
        x["package"] = "SOT-23-5"
    elif fault == "brand":
        x["brand"] = "other"
    else:
        x["pads"][0]["width"] += 1
    assert bind(s.products[0], rows, ref)["state"] == {"none": "UNMATCHED", "multi": "AMBIGUOUS"}.get(
        fault, "MISMATCH"
    )


def test_derating_and_changes(case):
    _, _, _, snap, _, _ = case
    a = resolve(*case, NOW)
    x = snap.products[2]

    def extra(key, value, unit):
        x.specs.append(
            Spec(
                key=key,
                typ={"value": value, "unit": unit},
                min=None,
                max=None,
                condition="fixture",
                evidenceId=x.datasheetId,
                basis="MEASURED",
            )
        )

    extra("effectiveRatio", "0.25", "1")
    extra("esr", "0.006", "Ohm")
    b = resolve(*case, NOW)
    assert b["bom"]["selectionId"] != a["bom"]["selectionId"]
    assert "CAPACITY_LIMIT" in {x["code"] for x in b["result"]["issues"]}
    assert "EFFECTIVE_CAP_UNKNOWN" in {x["code"] for x in a["result"]["issues"]}

    def metric(d, n):
        return next(x["result"] for x in d["result"]["steps"] if x["metric"] == n)

    assert metric(a, "outputRipple") != metric(b, "outputRipple")
    snap.products[1].specs[-1].max.value = "0.15"
    c = resolve(*case, NOW)
    assert metric(b, "inputWithCopper") != metric(c, "inputWithCopper")
    assert c["result"]["budgets"][0]["inputCurrent"] is None
    assert c["bom"]["status"] == "DRAFT"


def test_lock(case):
    d, _, _, snap, _, _ = case
    k = snap.products[-1].part
    d.locks = [
        PartLock(
            nodeId="n_buck",
            role="Rtop",
            manufacturer=k.manufacturer,
            mpn=k.mpn,
            lcscId=k.lcscId,
            reason="fixture",
        )
    ]
    r = resolve(*case, NOW)
    assert any(i["locked"] and i["part"]["lcscId"] == k.lcscId for i in r["selection"]["items"])
    d.locks[0].mpn += "X"
    with pytest.raises(ValueError, match="LOCK_CONFLICT"):
        resolve(*case, NOW)


def test_replay_csv():
    s, d = run()
    assert d == run()[1]
    rows = d["bom"]["procurement"]
    items = d["selection"]["items"]
    assert len(rows) == 7 and len(items) == 8
    assert d["result"]["request"]["mode"] == "RECHECK"
    assert d["result"]["request"]["selectionId"] == d["bom"]["selectionId"]
    assert d["result"]["verdict"] == "FAIL"
    assert all(x["stock"] == "UNKNOWN" for x in rows)
    items[5]["fit"] = "DNP"
    items[1]["part"]["mpn"] = ' =bad,"x"\n'
    buf = export_csv(items, rows, s)
    assert buf.startswith(b"\xef\xbb\xbf")
    rec = list(csv.DictReader(io.StringIO(buf.decode("utf-8-sig"))))
    assert len(rec) == 7
    assert next(r for r in rec if r["refdes"] == "L1")["mpn"].startswith("'")
    assert all(safe(x).startswith("'") for x in ["=a", " +a", "-a", "@a", "\na", "\ta"])


def test_query(case):
    part = case[3].products[0]
    part.offers = [offer(part.part, 1)]
    waits = []

    class Client:
        calls = 0

        def fetch(self, *args):
            self.calls += 1
            if self.calls == 1:
                raise Throttled(4)
            if self.calls == 2:
                raise TimeoutError
            return ([], "n") if args[-1] is None else ([part.model_dump()], None)

    client = Client()
    cache = {}

    def fetch(region):
        return query(client, "LCSC", region, part.part, {}, waits.append, cache, NOW)

    assert fetch("CN") == fetch("CN") == [part]
    assert client.calls == 4 and waits == [4, 2]
    fetch("US")
    assert client.calls == 6

    class Offline:
        def fetch(self, *a):
            raise TimeoutError

    with pytest.raises(TimeoutError):
        query(Offline(), "LCSC", "CN", part.part, {}, waits.append, {}, NOW)
    assert waits[-2:] == [1, 2]
    with pytest.raises(ValueError):
        offline(json.dumps({"source": "LIVE"}))
