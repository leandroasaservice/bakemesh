"""Runtime records shared by the pipeline steps."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class RunContext:
    run_id: str  # uuid4 hex
    audit_ts: datetime  # one value per run (MK-08)
    started_at: datetime
