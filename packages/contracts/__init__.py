from decimal import Decimal, localcontext
from typing import Annotated, Literal

import networkx as nx
from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Name = Annotated[str, Field(min_length=1, max_length=256)]
Dec = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$", max_length=84)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


SCALE = {
    "mV": ("V", -3),
    "mA": ("A", -3),
    "µA": ("A", -6),
    "uA": ("A", -6),
    "ms": ("s", -3),
    "µs": ("s", -6),
    "us": ("s", -6),
    "MHz": ("Hz", 6),
    "kHz": ("Hz", 3),
    "nH": ("H", -9),
    "µH": ("H", -6),
    "uH": ("H", -6),
    "pF": ("F", -12),
    "nF": ("F", -9),
    "µF": ("F", -6),
    "uF": ("F", -6),
    "mOhm": ("Ohm", -3),
    "kOhm": ("Ohm", 3),
    "%": ("1", -2),
}
UNITS = {"V", "A", "degC", "s", "W", "Hz", "H", "F", "Ohm", "K/W", "K", "V/s", "A/s", "ppm/K", "1"}


class Q(Model):
    value: Dec
    unit: Name

    @model_validator(mode="after")
    def normalize(self):
        d = Decimal(self.value)
        if len(d.as_tuple().digits) > 34 or d.as_tuple().exponent < -48:
            raise ValueError("精度超限")
        self.unit, scale = SCALE.get(self.unit, (self.unit, 0))
        if self.unit not in UNITS:
            raise ValueError("UNIT_MISMATCH")
        with localcontext() as ctx:
            ctx.prec = 34
            d = d.scaleb(scale).normalize()
        self.value = format(d, "f") if d else "0"
        if d.as_tuple().exponent < -48 or len(self.value.lstrip("-").split(".")[0]) > 34:
            raise ValueError("精度超限")
        return self

    def number(self, u):
        if self.unit != u:
            raise ValueError("UNIT_MISMATCH")
        return Decimal(self.value)


class Range(Model):
    min: Q
    nominal: Q
    max: Q

    def check(self, u):
        if not self.min.number(u) <= self.nominal.number(u) <= self.max.number(u):
            raise ValueError("范围顺序错误")


class Source(Model):
    id: Id
    label: Name
    voltage: Range
    continuousLimit: Q | None
    peakLimit: Q | None
    peakDuration: Q | None


class Step(Model):
    low: Q
    high: Q
    rise: Q
    fall: Q
    hold: Q
    maxDeviation: Dec
    recovery: Q


class Load(Model):
    id: Id
    label: Name
    voltage: Q
    tolerance: Dec
    ripplePp: Q | None
    light: Q | None
    continuous: Q
    peak: Q | None
    peakDuration: Q | None
    step: Step | None
    lowNoise: bool


class Trace(Model):
    path: str
    origin: Literal["USER", "POLICY", "UNKNOWN"]
    evidenceId: Id | None
    note: str | None
    confirmed: bool


class RequirementSpec(Model):
    source: Source
    loads: list[Load] = Field(min_length=1)
    ambient: Range | None
    currentReserve: Dec | None
    boards: int = Field(gt=0)
    objectives: list[Literal["COST", "EFFICIENCY", "PART_COUNT", "MIN_MARGIN"]] = Field(min_length=1)
    allowedPackages: list[str]
    constraints: list[str]
    traces: list[Trace] = Field(min_length=1)
    missing: list[str]

    @model_validator(mode="after")
    def check(self):
        s = self.source
        s.voltage.check("V")
        if s.voltage.min.number("V") <= 0:
            raise ValueError("输入须为正")
        if self.ambient:
            self.ambient.check("degC")
        if self.currentReserve is not None and Decimal(self.currentReserve) < 0:
            raise ValueError("负余量目标")
        if len(set(self.objectives)) != len(self.objectives):
            raise ValueError("重复目标")
        if len({l.id for l in self.loads}) != len(self.loads):
            raise ValueError("重复负载")
        for l in self.loads:
            if (
                l.voltage.number("V") <= 0
                or l.continuous.number("A") <= 0
                or not 0 <= Decimal(l.tolerance) < 1
            ):
                raise ValueError("负载参数错误")
            if l.light and not 0 <= l.light.number("A") <= l.continuous.number("A"):
                raise ValueError("轻载越界")
            if l.ripplePp and l.ripplePp.number("V") <= 0:
                raise ValueError("纹波限制须为正")
            if l.step:
                t = l.step
                if (
                    not t.high.number("A") > t.low.number("A") >= 0
                    or Decimal(t.maxDeviation) < 0
                    or min(q.number("s") for q in [t.rise, t.fall, t.hold, t.recovery]) <= 0
                ):
                    raise ValueError("阶跃无效")
        for c, p, d in [(s.continuousLimit, s.peakLimit, s.peakDuration)] + [
            (l.continuous, l.peak, l.peakDuration) for l in self.loads
        ]:
            if (
                c
                and c.number("A") <= 0
                or bool(p) != bool(d)
                or p
                and (p.number("A") < (c.number("A") if c else 0) or d.number("s") <= 0)
            ):
                raise ValueError("电流或峰值时长错误")
        return self


class Base(Model):
    id: Id
    label: Name


class Input(Base):
    kind: Literal["SOURCE"]
    sourceId: Id


class Stage(Base):
    kind: Literal["BUCK", "BOOST", "LDO"]
    profileId: Id | None


class Rail(Base):
    kind: Literal["RAIL"]
    netName: Annotated[str, Field(pattern="^[A-Z][A-Z0-9_]{0,47}$")]
    target: Q


class Sink(Base):
    kind: Literal["LOAD"]
    loadId: Id


class Port(Model):
    nodeId: Id
    port: Literal["IN", "OUT"]


class Edge(Model):
    id: Id
    origin: Port = Field(alias="from")
    to: Port


class PowerTree(Model):
    nodes: list[Annotated[Input | Stage | Rail | Sink, Field(discriminator="kind")]]
    edges: list[Edge]

    @model_validator(mode="after")
    def check(self):
        nodes = {n.id: n for n in self.nodes}
        g = nx.DiGraph()
        g.add_nodes_from(nodes)
        for e in self.edges:
            if e.origin.port != "OUT" or e.to.port != "IN":
                raise ValueError("端口方向错误")
            g.add_edge(e.origin.nodeId, e.to.nodeId)
        if not nx.is_directed_acyclic_graph(g):
            raise ValueError("GRAPH_CYCLE")
        names = [n.netName for n in self.nodes if isinstance(n, Rail)]
        if (
            "GND" in names
            or len(names) != len(set(names))
            or len(nodes) != len(self.nodes)
            or set(g) != set(nodes)
            or len(g.edges) != len(self.edges)
            or len({e.id for e in self.edges}) != len(self.edges)
        ):
            raise ValueError("图标识或边错误")
        if sum(isinstance(n, Input) for n in self.nodes) != 1:
            raise ValueError("只支持单源")
        for k, n in nodes.items():
            if g.in_degree(k) != int(not isinstance(n, Input)) or (
                g.out_degree(k) < 1
                if isinstance(n, Rail)
                else g.out_degree(k) != int(not isinstance(n, Sink))
            ):
                raise ValueError("节点连接数量错误")
            if isinstance(n, Rail) and n.target.number("V") <= 0:
                raise ValueError("母线目标须为正")
            if any(isinstance(n, Rail) == isinstance(nodes[v], Rail) for v in g[k]):
                raise ValueError("需经独立母线")
        return self


class DraftField(Model):
    path: Name
    raw: str | None
    unit: Name | None


class FormDraft(Model):
    draftRev: int = Field(gt=0)
    baseRevision: int = Field(gt=0)
    fields: list[DraftField]
    notes: str | None

    @model_validator(mode="after")
    def validate_paths(self):
        import re

        for f in self.fields:
            if not re.fullmatch(
                r"/(?:source|loads/\d+|ambient|objectives|constraints|allowedPackages|boards|currentReserve)(?:/[a-zA-Z0-9]+)*",
                f.path,
            ):
                raise ValueError("不可编辑的路径")
        if len({f.path for f in self.fields}) != len(self.fields):
            raise ValueError("重复字段")
        return self


class DesignPolicy(Model):
    id: Id = "policy_m1"
    version: Name = "1.0.0"
    maxBudgetIterations: int = 20
    maxHealAttempts: int = 3
    stockTtlSeconds: int = 86400
    maxQueryAttempts: int = 3
    maxCandidatesPerRole: int = 50
    maxCombinations: int = 10000
    requiredChecks: list[str] = ["INPUT", "V1", "V2", "BOM", "V3", "SAFETY", "V4"]
    requiredScenarios: list[Id] = ["sc_sweep"]
    simulationRequired: bool = True
    purchaseRegion: Name = "CN"
    assumptions: list[Trace] = []


class Evidence(Model):
    id: Id
    kind: Literal["USER_INPUT"]
    locator: Name
    revision: Name
    section: str | None
    hash: Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
    capturedAt: Annotated[str, Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")]


class PartLock(Model):
    nodeId: Id
    role: Name
    manufacturer: Name
    mpn: Name
    lcscId: Annotated[str, Field(pattern=r"^C[1-9][0-9]*$")] | None
    reason: Name


class DesignInput(Model):
    requirements: RequirementSpec
    tree: PowerTree
    policy: DesignPolicy
    locks: list[PartLock]
    evidence: list[Evidence] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.policy != DesignPolicy():
            raise ValueError("POLICY_MISMATCH")
        ids = {e.id for e in self.evidence}
        if len(ids) != len(self.evidence) or any(
            t.evidenceId not in ids for t in self.requirements.traces if t.origin != "UNKNOWN"
        ):
            raise ValueError("缺失原始输入依据")
        if any(
            t.origin == "POLICY" or (t.origin == "UNKNOWN" and t.confirmed)
            for t in self.requirements.traces
        ):
            raise ValueError("输入来源未授权")
        if any(
            lock.nodeId not in {n.id for n in self.tree.nodes if isinstance(n, Stage)}
            for lock in self.locks
        ):
            raise ValueError("锁定的转换级不存在")
        return self


class Create(Model):
    name: Name
