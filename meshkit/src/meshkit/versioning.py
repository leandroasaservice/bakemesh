"""MK-31: a breaking contract change must bump the major version.

``python -m meshkit.versioning --before A --after B`` compares two files; it exits 1 when
``datacontract breaking`` reports a breaking change and the major part of ``version`` is unchanged.
"""

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from datacontract.data_contract import DataContract
from datacontract.model.breaking import BreakingChangeLevel


@dataclass
class Report:
    breaking: list[str] = field(default_factory=list)  # "<rule> at <path>", one per breaking change
    major_bumped: bool = False
    before_major: int = 0
    after_major: int = 0

    @property
    def ok(self) -> bool:
        return not self.breaking or self.major_bumped


def _major(path: Path) -> int:
    return int(str(yaml.safe_load(path.read_text())["version"]).split(".")[0])


def check(before: Path, after: Path) -> Report:
    """Compare two versions of one contract as the consumers pinned to ``before`` see it."""
    result = DataContract(data_contract_file=str(before)).breaking(DataContract(data_contract_file=str(after)))
    breaking = [
        f"{e.rule_id.removeprefix('summary:')} at {e.path}"
        for e in result.summary
        if e.level == BreakingChangeLevel.ERROR
    ]
    old, new = _major(before), _major(after)
    return Report(breaking, new > old, old, new)


def _print(name: str, report: Report) -> None:
    if not report.breaking:
        print(f"{name}: no breaking changes")
    verdict = (
        f"allowed (major {report.before_major} → {report.after_major})"
        if report.major_bumped
        else f"NOT allowed (major stays {report.after_major})"
    )
    for entry in report.breaking:
        print(f"{name}: breaking {entry} -- {verdict}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m meshkit.versioning", description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    args = parser.parse_args(argv)
    report = check(args.before, args.after)
    _print(str(args.after), report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
