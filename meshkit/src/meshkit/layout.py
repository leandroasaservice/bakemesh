"""Where everything of a product lives: ``<root>/<domain>/<product>``."""

from dataclasses import dataclass
from pathlib import Path

_CONTRACT_SUFFIX = ".odcs.yaml"


@dataclass(frozen=True)
class Product:
    dir: Path

    @property
    def root(self) -> Path:
        return self.dir.parents[1]

    @property
    def domain(self) -> str:
        return self.dir.parent.name

    @property
    def name(self) -> str:
        return self.dir.name

    @property
    def contracts(self) -> list[Path]:
        return sorted((self.dir / "contracts").glob(f"*{_CONTRACT_SUFFIX}"))

    def transform_path(self, contract_path: Path, object_name: str) -> Path:
        stem = contract_path.name.removesuffix(_CONTRACT_SUFFIX)
        return self.dir / "transform" / stem / f"{object_name}.sql"

    def resolve(self, rel: str) -> Path:
        return self.root / rel
