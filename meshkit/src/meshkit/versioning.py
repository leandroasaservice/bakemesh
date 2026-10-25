"""MK-31/MK-32: a breaking contract change must bump the major version.

``python -m meshkit.versioning --before A --after B`` compares two files;
``python -m meshkit.versioning [--root DIR] [--ref REF]`` compares every contract under DIR with its copy at
git ref REF (default ``main``). Either exits 1 when ``datacontract breaking`` reports a breaking change and
the major part of ``version`` is unchanged.
"""

import argparse
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from datacontract.data_contract import DataContract
from datacontract.model.breaking import BreakingChangeLevel

from meshkit.errors import GuaranteeBroken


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


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def check_mesh(root: Path, ref: str = "main") -> dict[Path, Report]:
    """Compare every ``**/contracts/*.odcs.yaml`` under ``root`` with its copy at git ``ref``.

    A file absent at the ref is new and passes with an empty report.
    """
    root = Path(root)
    if _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode != 0:
        raise GuaranteeBroken("breaking change check", f"git ref {ref!r} not found in {root}")
    reports: dict[Path, Report] = {}
    for path in sorted(root.glob("**/contracts/*.odcs.yaml")):
        rel = path.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue  # .venv, .git, ...
        shown = _git(root, "show", f"{ref}:./{rel.as_posix()}")
        if shown.returncode != 0:
            reports[path] = Report()
            continue
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / path.name
            old.write_text(shown.stdout)
            reports[path] = check(old, path)
    return reports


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
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    parser.add_argument("--root", type=Path, default=Path("."), help="mesh root for the git-ref check")
    parser.add_argument("--ref", help="git ref to compare every contract with (default: main)")
    args = parser.parse_args(argv)
    if (args.before is None) != (args.after is None):
        parser.error("--before and --after go together")
    if args.before is not None and args.ref is not None:
        parser.error("--before/--after and --ref are separate modes")
    if args.before is not None:
        reports = {args.after: check(args.before, args.after)}
    else:
        try:
            reports = check_mesh(args.root, args.ref or "main")
        except GuaranteeBroken as e:
            print(f"meshkit: {e}", file=sys.stderr)
            return 1
    for path, report in reports.items():
        if args.before is not None or report.breaking:
            _print(str(path), report)
    return 0 if all(r.ok for r in reports.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
