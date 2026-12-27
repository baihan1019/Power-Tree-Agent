"""SI only. Call within the engine's decimal context."""

from decimal import Decimal as D
from itertools import product

E96 = tuple(
    map(
        int,
        [
            "100",
            "102",
            "105",
            "107",
            "110",
            "113",
            "115",
            "118",
            "121",
            "124",
            "127",
            "130",
            "133",
            "137",
            "140",
            "143",
            "147",
            "150",
            "154",
            "158",
            "162",
            "165",
            "169",
            "174",
            "178",
            "182",
            "187",
            "191",
            "196",
            "200",
            "205",
            "210",
            "215",
            "221",
            "226",
            "232",
            "237",
            "243",
            "249",
            "255",
            "261",
            "267",
            "274",
            "280",
            "287",
            "294",
            "301",
            "309",
            "316",
            "324",
            "332",
            "340",
            "348",
            "357",
            "365",
            "374",
            "383",
            "392",
            "402",
            "412",
            "422",
            "432",
            "442",
            "453",
            "464",
            "475",
            "487",
            "499",
            "511",
            "523",
            "536",
            "549",
            "562",
            "576",
            "590",
            "604",
            "619",
            "634",
            "649",
            "665",
            "681",
            "698",
            "715",
            "732",
            "750",
            "768",
            "787",
            "806",
            "825",
            "845",
            "866",
            "887",
            "909",
            "931",
            "953",
            "976",
        ],
    )
)


def series(bounds):
    lo, hi = bounds
    return [D(n * 10**k) for k in range(5) for n in E96 if lo <= n * 10**k <= hi]


def feedback(vo, refs, delta, p):
    """Envelope is monotone in Vref, upper R and reciprocal lower R."""
    upper, lower = p.get("armDelta", (delta, delta))
    tops = series(p["top"])
    if "seriesTop" in p:
        # Fixed physical R1+R3, not a synthesized single resistor.
        x, y = p["seriesTop"]
        if (
            x not in series(p["top"])
            or y not in series([100, 10000])
            or not p["top"][0] <= x + y <= p["top"][1]
        ):
            raise ValueError("SERIES_OUT_OF_RANGE")
        tops = [x + y]
    for a, b in product(tops, series(p["bottom"])):
        amin, amax = a * (1 - upper), a * (1 + upper)
        bmin, bmax = b * (1 - lower), b * (1 + lower)
        imax = refs[2] / bmin
        if imax > D(p["dividerMaxA"]) or max(imax * amax, refs[2]) > D(p["resistorMaxV"]):
            continue
        if max(imax**2 * amax, refs[2] ** 2 / bmin) > D(p["resistorMaxW"]):
            continue
        low = refs[0] * (1 + amin / bmax)
        high = refs[2] * (1 + amax / bmin)
        nom = refs[1] * (1 + a / b)
        yield (
            (max(abs(low - vo), abs(high - vo)) / vo, abs(nom - vo) / vo, nom * refs[1] / b, a, b),
            (low, nom, high),
        )


def inductance(vin, vo, load, hz, kind):
    return vo * (vin - vo) / (vin * kind * load * hz)


def ripple(vin, vo, L, hz):
    return (vin - vo) * (vo / vin) / (L * hz)


def cstep(step, hz, deviation):
    return 2 * step / (hz * deviation)


def cripple(di, hz, limit):
    return di / (8 * hz * limit)


def crossover(vo, c):
    return D("3.95") / (vo * c)


def feedforward(fo, rt):
    return 1 / (2 * D("3.141592653589793238462643383279503") * fo * rt)
