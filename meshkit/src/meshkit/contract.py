"""Load an ODCS contract with datacontract-cli's model and answer meshkit's questions of it."""

from dataclasses import dataclass
from datetime import timedelta
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from open_data_contract_standard.model import (
    OpenDataContractStandard,
    SchemaObject,
    SchemaProperty,
    Server,
)

from meshkit.errors import GuaranteeBroken

# ODCS slaProperties units meshkit understands for ``frequency`` (MK-33); any other unit is no promise.
_UNITS = {
    "min": "minutes", "minute": "minutes", "minutes": "minutes",
    "h": "hours", "hour": "hours", "hours": "hours",
    "d": "days", "day": "days", "days": "days",
    "w": "weeks", "week": "weeks", "weeks": "weeks",
}  # fmt: skip


@dataclass
class InputDecl:
    name: str
    contract: str
    object: str


def _custom(props, name: str, default: Any = None) -> Any:
    for p in props or []:
        if p.property == name:
            return p.value
    return default


def is_pii(prop: SchemaProperty) -> bool:
    return any(t.lower() == "pii" for t in prop.tags or [])


def is_restricted(prop: SchemaProperty) -> bool:
    return prop.classification == "restricted"


class Contract:
    def __init__(self, path: Path, odcs: OpenDataContractStandard) -> None:
        self.path = path
        self.odcs = odcs

    @property
    def id(self) -> str | None:
        return self.odcs.id

    @property
    def version(self) -> str | None:
        return self.odcs.version

    @property
    def major(self) -> int:
        return int(self.odcs.version.split(".")[0])

    @property
    def status(self) -> str | None:
        return self.odcs.status

    @property
    def domain(self) -> str | None:
        return self.odcs.domain

    @property
    def server(self) -> Server:
        servers = self.odcs.servers or []
        if len(servers) != 1:  # MK-35
            raise GuaranteeBroken(
                "placement",
                f"expected exactly one server, found {len(servers)}",
                contract=self.path,
            )
        return servers[0]

    @property
    def is_acl(self) -> bool:
        return self.server.type == "local" and self.server.format == "csv"

    def objects(self) -> list[SchemaObject]:
        return self.odcs.schema_ or []

    def object(self, name: str) -> SchemaObject:
        for obj in self.objects():
            if obj.name == name:
                return obj
        raise KeyError(name)

    def custom(self, name: str, default: Any = None) -> Any:
        return _custom(self.odcs.customProperties, name, default)

    @property
    def superseded_by(self) -> str | None:
        return self.custom("superseded_by")

    def inputs(self) -> list[InputDecl]:
        return [InputDecl(i["name"], i["contract"], i["object"]) for i in self.custom("inputs", [])]

    def grants_restricted(self, consumer_id: str) -> bool:
        """A ``roles`` entry names ``consumer_id`` with ``access: restricted``: it reads restricted columns in clear."""
        return any(r.role == consumer_id and r.access == "restricted" for r in self.odcs.roles or [])

    @property
    def frequency(self) -> timedelta | None:
        """The ``slaProperties`` ``frequency`` promise; ``None`` when there is none, its unit is not an MK-33 unit or
        its value is not a number."""
        sla = next((s for s in self.odcs.slaProperties or [] if s.property == "frequency"), None)
        unit = _UNITS.get(str(sla.unit).lower()) if sla else None
        try:
            return timedelta(**{unit: float(sla.value)}) if unit else None
        except (TypeError, ValueError):
            return None

    @property
    def threshold_pct(self) -> float:
        return float(self.custom("quarantine_threshold_pct", 100))


@cache
def load(path: Path) -> Contract:
    return Contract(path, OpenDataContractStandard.model_validate(yaml.safe_load(path.read_text())))
