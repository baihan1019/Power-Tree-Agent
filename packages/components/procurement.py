import csv
import io
import re
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from packages.adapters.lcsc.catalog import timestamp


def natural(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]


def procurement(items, snapshot, boards, now, live=False):
    if boards < 1:
        raise ValueError("INVALID_BOARDS")
    included = [i for i in items if i["fit"] == "FIT"]
    for k in ["refdes", "id"]:
        if len({i[k] for i in included}) != len(included):
            raise ValueError("DUPLICATE_ITEM")
    groups = {}
    products = {p.id: p for p in snapshot.products}
    for i in sorted(items, key=lambda x: natural(x["refdes"])):
        if i["fit"] != "FIT":
            continue
        p = products[i["productId"]]
        if p.part.model_dump() != i["part"]:
            raise ValueError("PART_ID_MISMATCH")
        groups.setdefault(p.id, []).append(i)
    rows = []
    for pid, group in groups.items():
        p = products[pid]
        n = len(group) * boards
        offers = [
            o
            for o in p.offers
            if o.channel == "LCSC"
            and o.region == snapshot.region == "CN"
            and timestamp(o.capturedAt) <= now
        ]
        o = max(offers, key=lambda x: (timestamp(x.capturedAt), x.id), default=None)
        qty = price = subtotal = None
        stock = smt = "UNKNOWN"
        if o:
            if o.moq and o.multiple:
                qty = ((max(n, o.moq) + o.multiple - 1) // o.multiple) * o.multiple
                tier = max((t for t in o.tiers if t.minQty <= qty), key=lambda x: x.minQty, default=None)
                if tier and o.currency:
                    price = tier.unitPrice
                    if o.currency in ("CNY", "USD", "EUR", "JPY"):
                        with localcontext() as ctx:
                            ctx.prec = 128
                            subtotal = str(
                                (Decimal(price) * qty).quantize(
                                    Decimal("1" if o.currency == "JPY" else "0.01"),
                                    rounding=ROUND_HALF_EVEN,
                                )
                            )
            if now >= timestamp(o.expiresAt):
                stock = "STALE"
            elif live and snapshot.source == "LIVE":
                smt = o.smt
                if o.inStock is not None:
                    if o.inStock < (qty or n):
                        stock = "SHORT"
                    elif qty:
                        stock = "IN_STOCK"
        rows.append(
            {
                "lcscId": p.part.lcscId,
                "itemIds": [i["id"] for i in group],
                "refdes": [i["refdes"] for i in group],
                "perBoard": len(group),
                "boards": boards,
                "requiredQty": n,
                "orderQty": qty,
                "offerId": o.id if o else None,
                "unitPrice": price,
                "currency": o.currency if o else None,
                "subtotal": subtotal,
                "stock": stock,
                "checkedAt": o.capturedAt if o else None,
                "expiresAt": o.expiresAt if o else None,
                "smt": smt,
            }
        )
    return rows


HEAD = [
    "refdes",
    "stageId",
    "role",
    "fit",
    "manufacturer",
    "mpn",
    "lcscId",
    "package",
    "nominalValue",
    "unit",
    "tolerance",
    "perBoard",
    "boards",
    "requiredQty",
    "orderQty",
    "stock",
    "checkedAt",
    "unitPrice",
    "currency",
    "subtotal",
    "smt",
    "edaMapping",
]


def safe(x):
    if isinstance(x, str) and (
        x.lstrip().startswith(("=", "+", "-", "@")) or x.startswith(("\t", "\n", "\r"))
    ):
        return "'" + x
    return x


def export_csv(items, rows, snapshot, summary=False):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(HEAD)
    products = {p.id: p for p in snapshot.products}
    for i in sorted(items, key=lambda x: natural(x["refdes"])):
        if i["fit"] != "FIT":
            continue
        p = products[i["productId"]]
        row = next(x for x in rows if i["id"] in x["itemIds"])
        first = row["itemIds"][0] == i["id"]
        if summary and not first:
            continue
        data = {
            **i,
            **i["part"],
            **row,
            "nominalValue": p.nominal.value if p.nominal else None,
            "unit": p.nominal.unit if p.nominal else None,
            "tolerance": p.tolerance,
            "edaMapping": "UNKNOWN" if i["binding"]["state"] == "VERIFIED" else i["binding"]["state"],
            "refdes": ",".join(row["refdes"]) if summary else i["refdes"],
        }
        if summary:
            data["role"] = ",".join(dict.fromkeys(t["role"] for t in items if t["id"] in row["itemIds"]))
        if not first:
            for k in ("orderQty", "requiredQty", "subtotal"):
                data[k] = None
        writer.writerow([safe(data[k]) for k in HEAD])
    return stream.getvalue().encode("utf-8-sig")
