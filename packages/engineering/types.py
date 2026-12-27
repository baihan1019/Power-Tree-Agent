from typing import Literal

from pydantic import Field, model_validator

from packages.contracts import Dec, Id, Model, Q

Verdict = Literal["PASS", "FAIL", "UNKNOWN", "NA", "WARN"]


class CalcRequest(Model):
    designId: Id
    stageIds: list[Id]
    profileIds: list[Id]
    mode: Literal["SYNTHESIZE", "RECHECK"] = "SYNTHESIZE"
    selectionId: Id | None = None
    scenarioIds: list[Id] = Field(default_factory=lambda: ["sc_sweep"])
    engineVersion: Literal["0.2.0"] = "0.2.0"

    @model_validator(mode="after")
    def link(self):
        if (self.mode == "RECHECK") != (self.selectionId is not None):
            raise ValueError("SELECTION_REQUIRED")
        return self


class Corner(Model):
    id: Id
    scenarioId: Id = "sc_sweep"
    stageId: Id
    vin: Q
    iout: Q
    ambient: Q | None
    overrides: dict[str, Q]


class Budget(Model):
    nodeId: Id
    cornerId: Id
    directLoad: Q
    childInputs: dict[Id, Q] = Field(default_factory=dict)
    totalOutput: Q
    inputCurrent: Q | None = None
    loss: Q | None = None
    efficiency: Dec | None = None
    reserve: Dec | None


class Criterion(Model):
    metric: str
    op: Literal["GE", "GT", "LE", "LT", "BETWEEN", "EQ"]
    lower: Q | None = None
    upper: Q | None = None
    required: bool = True


class Constraint(Model):
    stageId: Id
    role: str
    count: int = 1
    criteria: list[Criterion]
    allowedPackages: list[str]


class CalcStep(Model):
    id: Id
    stageId: Id
    cornerId: Id
    ruleId: Id
    inputs: dict[str, Q]
    metric: str
    result: Q | None
    criterion: Criterion | None = None
    margin: Dec | None = None
    status: Verdict
    evidenceIds: list[Id] = Field(default_factory=lambda: ["ev_ti", "ev_sweep"])


class Choice(Model):
    stageId: Id
    role: str
    theoretical: Q | None
    nominal: Q | None
    effective: Q | None
    series: str | None
    itemIds: list[Id] = Field(default_factory=list)
    stepIds: list[Id]


class Issue(Model):
    id: Id
    code: str
    level: Literal["ERROR"] = "ERROR"
    verdict: Verdict
    gate: Literal["V1", "V2", "INPUT"] = "V2"
    blocking: bool = True
    nodeId: Id | None
    edgeId: None = None
    itemId: None = None
    instanceId: None = None
    cornerId: Id | None = None
    path: str = ""
    actual: Q | None = None
    criterion: Criterion | None = None
    message: str
    remedy: str
    evidenceIds: list[Id] = Field(default_factory=lambda: ["ev_ti", "ev_sweep"])
    repair: None = None


class CalculationResult(Model):
    request: CalcRequest
    iterations: int = 0
    converged: bool = False
    corners: list[Corner] = Field(default_factory=list)
    budgets: list[Budget] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    steps: list[CalcStep] = Field(default_factory=list)
    choices: list[Choice] = Field(default_factory=list)
    verdict: Verdict = "UNKNOWN"
    issues: list[Issue] = Field(default_factory=list)
