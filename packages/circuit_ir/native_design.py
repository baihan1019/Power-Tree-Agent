"""Input limits are the supported hardware group, not a general release."""

import re
from decimal import ROUND_CEILING, localcontext
from decimal import Decimal as D

from packages.circuit_ir.candidate import compile_tb2
from packages.circuit_ir.tb2_sheet import build
from packages.planner.tree import CTX, NUM, fmt, resize


def plan(
    min_v="9",
    max_v="16",
    load_ma="800",
    cin_uf="22",
    ldo_ma=None,
    boost_ma=None,
    topology="auto",
    output_v=None,
    cff_pf=None,
    joint_group=None,
):
    if cff_pf is not None and output_v is None:
        raise ValueError("CFF_CONTEXT")
    if ldo_ma is not None or boost_ma is not None or topology != "auto":
        from .rails import tree

        if output_v is not None or cin_uf != "22" or not ldo_ma or not boost_ma:
            raise ValueError("TREE_ARGUMENTS")
        return tree(
            {"minV": min_v, "maxV": max_v, "directMA": load_ma, "ldoMA": ldo_ma, "boostMA": boost_ma},
            topology,
            joint_group,
        )
    if joint_group is not None:
        raise ValueError("TREE_REQUIRED")
    values = (min_v, max_v, load_ma, cin_uf)
    if not all(isinstance(x, str) and re.fullmatch(NUM, x) and D(x) > 0 for x in values):
        raise ValueError("NUMBER")
    with localcontext(CTX):
        lo, hi, ma, cin = map(D, values)
        if not 9 <= lo <= hi <= 16 or ma > 1100 or cin > 44:
            raise ValueError("BUCK_TEMPLATE_RANGE")
        from packages.engineering.variable import select

        result = resize(lo, hi, ma / 1000) if output_v is None else select(output_v, lo, hi, ma)
        if output_v is None and (result["status"] != "DRAFT" or result["electrical"] == "FAIL"):
            raise ValueError("BUCK_BLOCKED " + result["status"])
        sheet = build()
        parts = sheet["parts"]
        if output_v is None and result["parts"] != {i["ref"]: i["code"] for i in parts}:
            raise ValueError("REFERENCE_GROUP_CHANGED")
        c = next(i for i in compile_tb2()["ir"]["instances"] if i["refdes"] == "C1")["value"]
        if c["unit"] != "F" or D(c["value"]) != D("0.000022"):
            raise ValueError("CAP_DRIFT")
        unit = D(c["value"]) * 1000000
        count = int((cin / unit).to_integral_value(rounding=ROUND_CEILING))
        if count == 2:
            parts.append(next(i for i in parts if i["ref"] == "C1") | {"ref": "C12", "x": 60})
            sheet["pins"].update({"C12.1": "VIN", "C12.2": "GND"})
            sheet["wires"].extend(
                [
                    {"name": "VIN", "line": [[60, 330], [60, 420], [150, 420]]},
                    {"name": "GND", "line": [[60, 290], [60, 230], [150, 230]]},
                ]
            )
        sheet["texts"] = list(sheet["texts"])
        sheet["texts"][0] = (85, 755, f"POWER TREE   /   +5 V   {fmt(ma)} mA   |   ENGINEERING DRAFT")
        sheet["texts"][1] = (
            85,
            715,
            f"01   {fmt(lo)} - {fmt(hi)} V DC    /    CIN {count} x {fmt(unit)} uF",
        )
        sheet["calculation"] = result
        sheet["request"] = {"min_v": fmt(lo), "max_v": fmt(hi), "load_ma": fmt(ma), "cin_uf": fmt(cin)}
        if output_v is not None:
            sheet["request"]["output_v"] = result["targetV"]
            sheet["kind"] = "VARIABLE_DRAFT"
            from packages.engineering.variable import CAPS

            pf = "39" if cff_pf is None else cff_pf
            if pf not in CAPS:
                raise ValueError("CFF_GROUP")
            code, mpn, label = CAPS[pf]
            sheet["request"]["cff_pf"] = pf
            result.update(cffPF=pf, cffCode=code, cffLabel=label, cffMpn=mpn)
            for part in parts:
                if part["ref"] in ("C4", "C6"):
                    part.update(code=code, mpn=mpn)
            next(i for i in parts if i["ref"] == "R2").update(code=result["code"], mpn=result["mpn"])
            sheet["texts"][0] = (
                85,
                755,
                f"POWER TREE    /    {result['targetV']} V   {fmt(ma)} mA   |   ENGINEERING DRAFT",
            )
        return sheet
