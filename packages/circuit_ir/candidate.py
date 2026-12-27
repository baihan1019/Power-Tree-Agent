"""Local diagnostic compiler. No EDA execution or production artifact is issued."""

import json
from functools import lru_cache

from packages.components.service import run

from .diagnostic import TEMPLATE, digest, project
from .symbols import load_symbols, place


def endpoint(s):
    ref, pin = s.split(".")
    return {"instanceId": "inst_" + ref.lower(), "pin": pin}


@lru_cache(maxsize=1)
def baseline():
    snap, data = run(revised=True)
    layout = place(data, load_symbols())
    projection = project(data)
    values = {p.id: p.nominal.model_dump() if p.nominal else None for p in snap.products}
    identities = {i["refdes"]: i for i in projection["instances"]}
    instances = [
        {
            "id": "inst_" + i["refdes"].lower(),
            "stageId": i["stageId"],
            "itemId": i["id"],
            "refdes": i["refdes"],
            "role": i["role"],
            "fit": i["fit"],
            "bindingHash": identities[i["refdes"]]["bindingHash"],
            "value": values[i["productId"]],
            "pinNumbers": sorted(p["number"] for p in i["binding"]["pins"]),
        }
        for i in data["selection"]["items"]
    ]
    nets = []
    ports = []
    marks = []
    page = "page_tb2"

    def mark(kind, x, y, net=None, text=None, port=None, pin=None):
        marks.append(
            {
                "id": f"mark_{len(marks)}",
                "pageId": page,
                "kind": kind,
                "at": {"x": x, "y": y},
                "netId": net,
                "portId": port,
                "endpoint": pin,
                "text": text,
            }
        )

    for n in projection["nets"]:
        name = n["name"]
        local = n["scope"] == "LOCAL"
        key = "net_" + name.lower()
        rail = {"VIN": "n_raw", "VOUT": "n_5v"}.get(name)
        nets.append(
            dict(
                id=key,
                name=name,
                scope="LOCAL" if local else "GLOBAL",
                stageId="n_buck" if local else None,
                railNodeId=rail,
                endpoints=list(map(endpoint, n["endpoints"])),
                **{"class": n["class"]},
            )
        )
        if not local:
            port = "port_" + name.lower()
            ports.append(
                {
                    "id": port,
                    "nodeId": "n_io" if name == "VOUT" else "n_in",
                    "netId": key,
                    "kind": n["scope"],
                }
            )
            mark("PORT", 100 + len(ports) * 150, 370, key, name, port)
    ir = {
        "designId": data["selection"]["designId"],
        "bomId": "draft_" + projection["selectionId"],
        "templates": [{"id": "template_tps54202_trim", "kind": "DeviceTemplate", "hash": TEMPLATE}],
        "instances": instances,
        "nets": nets,
        "ports": ports,
        "noConnects": [{"endpoint": endpoint("U1.5"), "ruleId": "en_float", "reason": "TB2 EN float"}],
    }
    placements = []
    wires = []
    for part in layout["parts"]:
        ref = part["ref"].lower()
        placements.append(
            {
                "id": "place_" + ref,
                "instanceId": "inst_" + ref,
                "pageId": page,
                "anchor": {"x": part["cx"], "y": part["cy"]},
                "rotation": 0,
                "mirror": False,
                "geometryHash": part["geometryHash"],
            }
        )
        for pin in part["pins"]:
            x, y, end = pin["x"], pin["y"], pin["endX"]
            if end is None:
                mark("NC", x, y, pin=endpoint(pin["endpoint"]))
                continue
            net = "net_" + pin["net"].lower()
            wires.append(
                {
                    "id": f"wire_{len(wires)}",
                    "pageId": page,
                    "netId": net,
                    "points": [{"x": x, "y": y}, {"x": end, "y": y}],
                }
            )
            mark("NET_LABEL", end, y, net, pin["net"])
    dsl = {
        "irId": "study_tb2",
        "irHash": digest(ir),
        "layoutVersion": "study_1",
        "coordinateUnit": "LIBRARY_RAW",
        "grid": 5,
        "pages": [{"id": page, "name": "TB2", "width": 810, "height": 400}],
        "placements": placements,
        "wires": wires,
        "marks": marks,
    }
    return json.dumps(
        {
            "kind": "UNRELEASED_STUDY",
            "ir": ir,
            "dsl": dsl,
            "identities": identities,
            "layout": layout,
            "canWrite": False,
        }
    )


def verify(candidate):
    if digest(candidate) != digest(json.loads(baseline())):
        raise ValueError("STUDY_DRIFT")
    dsl = candidate["dsl"]
    expected = {
        (e["instanceId"], e["pin"]): n["id"] for n in candidate["ir"]["nets"] for e in n["endpoints"]
    }
    pins = {
        (pin["x"], pin["y"]): endpoint(pin["endpoint"])
        for p in candidate["layout"]["parts"]
        for pin in p["pins"]
    }
    labels = {(m["at"]["x"], m["at"]["y"]): m["netId"] for m in dsl["marks"] if m["kind"] == "NET_LABEL"}
    for wire in dsl["wires"]:
        a, b = wire["points"]
        e = pins.pop((a["x"], a["y"]))
        if not (
            expected.pop((e["instanceId"], e["pin"])) == wire["netId"] == labels.pop((b["x"], b["y"]))
            and a["y"] == b["y"]
            and a["x"] != b["x"]
        ):
            raise ValueError("NET_CONFLICT")
    if expected or labels or list(pins.values()) != [endpoint("U1.5")]:
        raise ValueError("PIN_UNCONNECTED")
    return len(dsl["wires"])


def compile_tb2():
    result = json.loads(baseline())
    verify(result)
    return result
