"""Runtime records shared by the pipeline steps."""

from dataclasses import dataclass
from datetime import datetime

from meshkit.contract import Contract


@dataclass
class RunContext:
    run_id: str  # uuid4 hex
    audit_ts: datetime  # one value per run (MK-08)
    started_at: datetime


@dataclass
class PortResult:
    port: str  # "<schema>.<object>"
    contract: Contract
    input_rows: int
    published_rows: int
    quarantined_rows: int
