"""Read-only catalog boundary. Network clients are supplied by the authorized host."""

import hashlib
import json
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from packages.contracts import Dec, Id, Model, Name, Q


def digest(x):
    return hashlib.sha256(
        json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def timestamp(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError("TIMEZONE_REQUIRED")
    return t


class Key(Model):
    manufacturer: Name
    mpn: Name
    lcscId: Annotated[str, Field(pattern=r"^C[1-9][0-9]*$")]
    package: Name


class Tier(Model):
    minQty: int = Field(gt=0)
    unitPrice: Dec


class Offer(Model):
    id: Id
    part: Key
    channel: Name
    region: Name
    capturedAt: Name
    expiresAt: Name
    inStock: int | None = Field(ge=0)
    moq: int | None = Field(gt=0)
    multiple: int | None = Field(gt=0)
    currency: Name | None
    tiers: list[Tier]
    smt: Literal["VERIFIED", "UNAVAILABLE", "UNKNOWN"]
    evidenceId: Id

    @model_validator(mode="after")
    def validate_offer(self):
        if (
            timestamp(self.expiresAt) <= timestamp(self.capturedAt)
            or len({t.minQty for t in self.tiers}) != len(self.tiers)
            or any(Decimal(t.unitPrice) < 0 for t in self.tiers)
        ):
            raise ValueError("INVALID_OFFER")
        return self


class Spec(Model):
    key: Name
    min: Q | None
    typ: Q | None
    max: Q | None
    condition: Name
    evidenceId: Id
    basis: Literal["RECOMMENDED", "TYPICAL", "GUARANTEED", "CURVE", "MEASURED"]
    curve: None = None


class Product(Model):
    id: Id
    part: Key
    category: Literal["IC", "INDUCTOR", "CAPACITOR", "RESISTOR"]
    nominal: Q | None
    tolerance: Dec | None
    specs: list[Spec] = Field(min_length=1)
    datasheetId: Id
    offers: list[Offer]

    @model_validator(mode="after")
    def consistent(self):
        if any(x.part != self.part for x in self.offers):
            raise ValueError("PART_ID_MISMATCH")
        if self.category != "IC":
            unit = {"INDUCTOR": "H", "RESISTOR": "Ohm", "CAPACITOR": "F"}[self.category]
            if (
                self.nominal is None
                or self.nominal.number(unit) <= 0
                or self.tolerance is None
                or not 0 <= Decimal(self.tolerance) < 1
            ):
                raise ValueError("INVALID_RATING")
        if len({s.key for s in self.specs}) != len(self.specs):
            raise ValueError("AMBIGUOUS_SPEC")
        for s in self.specs:
            values = [q for q in (s.min, s.typ, s.max) if q]
            if (
                not values
                or len({q.unit for q in values}) != 1
                or any(Decimal(q.value) < 0 for q in values)
            ):
                raise ValueError("INVALID_SPEC")
        return self

    def rating(self, key, unit):
        x = next((s for s in self.specs if s.key == key), None)
        if not x:
            return None
        value = x.min or x.max or x.typ
        return value.number(unit)


class Source(Model):
    id: Id
    kind: Literal["CATALOG", "MANUAL", "RUN"]
    locator: Name
    revision: Name
    section: Name | None
    hash: Annotated[str, Field(pattern="^[a-f0-9]{64}$")]
    capturedAt: Name


class Snapshot(Model):
    source: Literal["IMPORT", "LIVE", "FIXTURE"]
    region: Name
    capturedAt: Name
    products: list[Product] = Field(min_length=1)
    evidence: list[Source] = Field(min_length=1)

    @model_validator(mode="after")
    def refs(self):
        timestamp(self.capturedAt)
        ids = {e.id for e in self.evidence}
        if (
            len(ids) != len(self.evidence)
            or len({p.id for p in self.products}) != len(self.products)
            or len({p.part.lcscId for p in self.products}) != len(self.products)
        ):
            raise ValueError("DUPLICATE_CATALOG_KEY")
        for p in self.products:
            if (
                not {p.datasheetId, *(s.evidenceId for s in p.specs), *(o.evidenceId for o in p.offers)}
                <= ids
            ):
                raise ValueError("MISSING_EVIDENCE")
        return self


def offline(raw):
    snapshot = Snapshot.model_validate_json(raw)
    snapshot.source = "IMPORT"
    return snapshot


class Throttled(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


def query(client, channel, region, key, conditions, wait, cache, now):
    """Adapter contract: fetch returns (products, next cursor); no hardcoded private endpoints."""
    cache_key = digest([channel, region, key.model_dump(), conditions])
    if cache_key in cache and now < cache[cache_key][0]:
        return cache[cache_key][1]
    cursor = None
    seen = set()
    products = []
    for _ in range(50):
        if cursor in seen:
            raise ValueError("PAGINATION_LOOP")
        seen.add(cursor)
        for attempt in range(3):
            try:
                batch, next_cursor = client.fetch(channel, region, key, conditions, cursor)
                break
            except (Throttled, TimeoutError) as exc:
                if attempt == 2:
                    raise
                wait(max(2**attempt, getattr(exc, "seconds", 0)))
        for item in batch:
            product = Product.model_validate(item)
            if product.part == key:
                products.append(product)
        if next_cursor is None:
            expiry = min((timestamp(o.expiresAt) for p in products for o in p.offers), default=now)
            cache[cache_key] = (expiry, products)
            return products
        cursor = next_cursor
    raise ValueError("SEARCH_INCOMPLETE")
