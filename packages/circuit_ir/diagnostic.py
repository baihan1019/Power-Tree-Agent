"""Read-only TB2 projection. This is deliberately not a releasable CircuitIR."""

from collections import Counter

from packages.adapters.lcsc.catalog import digest
from packages.engineering import frozen

ITEMS = "5d808081cf9565b8ccdaddf1bc6e53b360ad8c51cee544a05ce8cab2d42d9428"
TEMPLATE = "17bee1def50f035c5be6ac0863da05c9a205adb38861cd09970cf0bebd5c38a5"

# Independent physical endpoint fixture for the M3.2 series-trim group.
PHYSICAL = {
    "VIN": "C1.1 U1.3",
    "VOUT": "L1.2 C2.1 C5.1 R1.1 C4.1 C6.1",
    "GND": "C1.2 C2.2 C5.2 R2.2 U1.1",
    "N_BUCK_SW": "U1.2 L1.1 C3.2",
    "N_BUCK_BOOT": "C3.1 U1.6",
    "N_BUCK_FB": "U1.4 R2.1 R3.2 C4.2 C6.2",
    "N_BUCK_FB_MID": "R1.2 R3.1",
    "NC": "U1.5",
}


def compare(expected, observed):
    """Compare a normalized, local projection. Reject missing or extra fields."""
    if not isinstance(observed, dict) or set(observed) != set(expected):
        return ["FORMAT"]
    errors = []
    for key in expected:
        if key not in ("instances", "nets", "nc") and observed[key] != expected[key]:
            errors.append("CONTEXT:" + key)
    for key, id_key in (("instances", "refdes"), ("nets", "name")):
        if not isinstance(observed[key], list):
            return ["FORMAT"]
        wanted = {row[id_key]: row for row in expected[key]}
        seen = set()
        for row in observed[key]:
            if not isinstance(row, dict) or not isinstance(row.get(id_key), str):
                return ["FORMAT"]
            name = row[id_key]
            if name in seen or name not in wanted:
                errors.append("UNEXPECTED:" + name)
                continue
            seen.add(name)
            if key == "instances":
                if row != wanted[name]:
                    errors.append("IDENTITY:" + name)
                continue
            endpoints = row.get("endpoints")
            if not isinstance(endpoints, list) or not all(isinstance(x, str) for x in endpoints):
                return ["FORMAT"]
            if {**row, "endpoints": sorted(endpoints)} != wanted[name]:
                errors.append("NET:" + name)
                delta = Counter(endpoints)
                delta.subtract(wanted[name]["endpoints"])
                errors.extend(f"{name}:{pin}:{delta[pin]:+}" for pin in sorted(delta) if delta[pin])
        errors.extend("MISSING:" + name for name in sorted(wanted.keys() - seen))
    if observed["nc"] != expected["nc"]:
        errors.append("NC")
    return sorted(errors)


def project(data):
    selection, bom, result = data["selection"], data["bom"], data["result"]
    items = selection["items"]
    req = result["request"]
    if (
        bom["selectionId"] != "sel_" + digest(selection)[:32]
        or bom["recheckCalcId"] != "calc_" + digest(result)[:32]
        or req["mode"] != "RECHECK"
        or req["selectionId"] != bom["selectionId"]
        or req["designId"] != selection["designId"]
        or selection["snapshotId"] != bom["offerSnapshotId"]
    ):
        raise ValueError("RECHECK_DRIFT")
    if digest(items) != ITEMS:
        raise ValueError("UNSUPPORTED_GROUP")
    template = frozen("template-trim", TEMPLATE)
    slots = {x["role"]: x for x in template["slots"]}
    nets = {
        n["name"]: {
            "name": ("N_BUCK_" if n["scope"] == "LOCAL" else "") + n["name"],
            "scope": n["scope"],
            "class": n["class"],
            "endpoints": [],
        }
        for n in template["nets"]
    }
    nc, instances = [], []
    for item in items:
        binding, ref = item["binding"], item["refdes"]
        if binding != data["bindings"][item["productId"]] or binding["state"] != "VERIFIED":
            raise ValueError("BINDING_DRIFT")
        slot = slots[item["role"]]
        instances.append(
            {
                "refdes": ref,
                "role": item["role"],
                "itemId": item["id"],
                "bindingHash": digest(binding),
                **item["part"],
            }
        )
        for pin in binding["pins"]:
            endpoint = ref + "." + pin["number"]
            target = slot["pinRoles"][pin["role"]]
            if target == "NC":
                if not pin["ncAllowed"]:
                    raise ValueError("NC_FORBIDDEN")
                nc.append(endpoint)
            else:
                nets[target]["endpoints"].append(endpoint)
    for net in nets.values():
        net["endpoints"].sort()
    actual = {n["name"]: n["endpoints"] for n in nets.values()}
    actual["NC"] = nc
    if actual != {k: sorted(v.split()) for k, v in PHYSICAL.items()}:
        raise ValueError("TEMPLATE_MISMATCH")
    return {
        "kind": "TB2_DIAGNOSTIC_ONLY",
        "selectionId": bom["selectionId"],
        "recheckCalcId": bom["recheckCalcId"],
        "templateHash": TEMPLATE,
        "instances": sorted(instances, key=lambda x: x["refdes"]),
        "nets": list(nets.values()),
        "nc": nc,
    }


def diagnostic(data):
    try:
        return {"projection": project(data), "error": None}
    except (KeyError, TypeError, ValueError) as exc:
        reason = str(exc)
        return {
            "projection": None,
            "error": reason
            if reason
            in {
                "RECHECK_DRIFT",
                "UNSUPPORTED_GROUP",
                "BINDING_DRIFT",
                "NC_FORBIDDEN",
                "TEMPLATE_MISMATCH",
            }
            else "INVALID_INPUT",
        }
