"""Samsung CL32A476KOJNNN# typical DC bias, 25 C, 120 Hz, 0.5 Vrms."""

from decimal import Decimal as D
from itertools import pairwise

SOURCE = "https://product.samsungsem.com/mlcc/CL32A476KOJNNN.do"
# Selected manufacturer graph points, V and delta C (%). Linear interpolation.
DATA = (
    (0, 0),
    (0.5, 1.39139),
    (0.719, 1.61894),
    (1, 0.62861),
    (1.469, -2.857),
    (2, -7.72303),
    (2.5, -13.42522),
    (3, -19.52912),
    (3.5, -25.41942),
    (4, -31.09441),
    (4.481, -36.20032),
    (4.67795, -38.16610),
    (4.7808, -39.15583),
    (4.88785, -40.15787),
    (5, -41.17804175),
    (5.11605, -42.21502),
    (5.2344, -43.26204),
    (5.35535, -44.31675),
)
POINTS = tuple((D(str(v)), D(str(y))) for v, y in DATA)


def effective(v, side=0):
    v = D(str(v))
    if not v.is_finite() or side not in (-1, 0, 1):
        raise ValueError("BIAS_DOMAIN")
    for (x, a), (z, b) in pairwise(POINTS):
        if x <= v <= z:
            reduction = a + (b - a) * (v - x) / (z - x)
            return (188 * (1 + reduction / 100) * (1 + D(side) / 10)).quantize(D(".000001"))
    raise ValueError("BIAS_DOMAIN")


def corner_uf(side):
    return effective(D(5) - D(side) / 4, side)


def summary():
    return {
        "source": SOURCE,
        "mpn": "CL32A476KOJNNNE",
        "code": "C2932477",
        "typicalOnly": True,
        "nominalUF": 188,
        "temperatureC": 25,
        "frequencyHz": 120,
        "signalVrms": 0.5,
        "cases": [
            {"side": s, "biasV": 5 - s / 4, "effectiveUF": float(corner_uf(s))} for s in (-1, 0, 1)
        ],
    }
