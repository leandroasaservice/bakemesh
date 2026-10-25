"""MK-01: ``datacontract lint`` on every contract before any data is read."""

from collections.abc import Iterable
from pathlib import Path

from datacontract.data_contract import DataContract
from datacontract.model.run import ResultEnum

from meshkit.errors import GuaranteeBroken

_FAILED = (ResultEnum.failed, ResultEnum.error)


def lint_all(paths: Iterable[Path]) -> None:
    """Lint every contract; raise one ``GuaranteeBroken`` naming each failing file and lint check."""
    failures: list[str] = []
    failing: list[Path] = []
    for path in paths:
        run = DataContract(data_contract_file=str(path)).lint()
        if run.result in _FAILED:
            failing.append(path)
            for c in (c for c in run.checks if c.result in _FAILED):
                failures.append(f"{path.name}: {c.name}: {' '.join((c.reason or '').split())}")
    if failures:
        raise GuaranteeBroken(
            "contract lint",
            "; ".join(failures),
            contract=failing[0] if len(failing) == 1 else None,
        )
