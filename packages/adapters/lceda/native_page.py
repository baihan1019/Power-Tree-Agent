"""Finalize only a freshly generated, closed schematic before its first reopen."""

import json


def records(page):
    for line in page.read_text(encoding="utf8").splitlines():
        head, data = line.split("||", 1)
        h = json.loads(head)
        if data in ("|", ""):
            yield {"type": "DELETED"}, {}, line
            continue
        yield (
            h,
            json.loads(data.removesuffix("|")) if h["type"] in {"META", "DOCHEAD", "ATTR"} else {},
            line,
        )


def check_parent(page):
    (cfg,) = page.parent.glob("*.ecfg")
    head, body, _ = next(records(cfg))
    if head["type"] != "DOCHEAD" or body["docType"] != "SCH":
        raise ValueError("PARENT_TYPE")
    rows = list(records(page))
    (start,) = [
        i for i, (h, b, _) in enumerate(rows) if h["type"] == "DOCHEAD" and b["docType"] == "SCH_PAGE"
    ]
    if any(h["type"] == "DOCHEAD" for h, _, _ in rows[start + 1 :]):
        raise ValueError("UNEXPECTED_DOCUMENT")
    (meta,) = [b for h, b, _ in rows[start:] if h["type"] == "META"]
    if not body["uuid"] or body["uuid"] != meta["schematic"]:
        raise ValueError("PARENT_UUID")
    return rows, start, body["uuid"]


def finalize(project, work, page_id):
    (page,) = project.rglob("*.esch2")
    if page.resolve() != page or not page.is_relative_to(project):
        raise ValueError("PAGE_LINK")
    rows, start, _ = check_parent(page)
    if rows[start][1]["uuid"] != page_id:
        raise ValueError("PAGE_ID")
    backup = work / "before.esch2"
    with backup.open("xb") as f:
        f.write(page.read_bytes())
    lines = [line for _, _, line in rows]
    refs = {
        a["parentId"]: a["value"]
        for h, a, _ in rows[start:]
        if h["type"] == "ATTR" and a["key"] == "Designator"
    }
    devices = {}
    for h, a, _ in rows[:start]:
        if h["type"] == "DOCHEAD":
            uid = a["uuid"]
        if h["type"] == "META" and "attributes" in a:
            devices[uid] = a["attributes"]
    bindings = {
        a["parentId"]: a["value"]
        for h, a, _ in rows[start:]
        if h["type"] == "ATTR" and a["key"] == "Device"
    }
    for i, (h, a, _) in enumerate(rows[start:], start):
        if h["type"] != "ATTR" or a["key"] != "Name" or a.get("parentId") not in refs:
            continue
        lib = devices[bindings[a["parentId"]]]
        if (
            lib.get("Name") == "={Value}"
            and lib.get("Value")
            and a["value"]
            and a["value"] == lib["Manufacturer Part"]
        ):
            a.update(value=None, valueVisible=True)
            designator = next(
                b
                for k, b, _ in rows[start:]
                if k["type"] == "ATTR" and b["key"] == "Designator" and b["parentId"] == a["parentId"]
            )
            a.update(x=designator["x"], y=designator["y"] - 10, rotation=0, fontSize=9)
            lines[i] = json.dumps(h) + "||" + json.dumps(a, ensure_ascii=False) + "|"
    if not any(h["type"] == "CANVAS" for h, _, _ in rows[start:]):
        lines.insert(start + 1, '{"type":"CANVAS","ticket":1,"id":"CANVAS"}||{"originX":0,"originY":0}|')
    tmp = page.with_suffix(".pending")
    with tmp.open("x", encoding="utf8", newline="\n") as f:
        f.write("\n".join(lines))
    tmp.replace(page)
