"""``python -m meshportal build | search | show``: the discovery commands behind ``task discover``, ``find``, ``show``.

Exit codes: ``search`` 0 when something matches, 1 when nothing does; ``show`` 0 when the id exists, 1 when no
output contract has it; ``build`` 0 when built, 1 when a contract cannot be loaded (the previous index and page are
kept). A usage error exits 2. ``search`` and ``show`` rebuild the index in memory on every call, so they are never
stale.
"""

import argparse
import os
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from meshportal import cards, index, page, search


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m meshportal", description="Find the mesh's data products.")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="write <out>/index.sqlite and <out>/index.html")
    build.add_argument("--root", type=Path, default=Path("."), help="mesh root (default: .)")
    build.add_argument("--out", type=Path, help="output folder (default: <root>/discovery)")
    find = sub.add_parser("search", help="list the output contracts matching every word, best match first")
    find.add_argument("term", nargs="+", help="words to search for")
    find.add_argument("--root", type=Path, default=Path("."), help="mesh root (default: .)")
    show = sub.add_parser("show", help="print the card of every version of an output contract")
    show.add_argument("id", help="contract id, e.g. ordering.customers")
    show.add_argument("--root", type=Path, default=Path("."), help="mesh root (default: .)")
    return parser


def _replace(target: Path, write) -> Path:
    """Write ``target``'s new content to a temporary file beside it and return that file."""
    fd, tmp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    write(Path(tmp))
    return Path(tmp)


def _build(root: Path, out: Path | None) -> int:
    built_at = datetime.now()
    con = index.build(root, now=built_at)
    out = out or root / "discovery"
    out.mkdir(parents=True, exist_ok=True)
    db, html = out / "index.sqlite", out / "index.html"
    href = Path(os.path.relpath(root.resolve(), out.resolve())).as_posix()

    def write_db(path: Path) -> None:
        disk = sqlite3.connect(path)
        with disk:
            con.backup(disk)
        disk.close()

    staged = []
    try:
        staged.append((_replace(db, write_db), db))
        staged.append(
            (_replace(html, lambda p: p.write_text(page.render(con, built_at, href), encoding="utf-8")), html)
        )
    except BaseException:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
        raise
    for tmp, target in staged:
        os.replace(tmp, target)
    (n,) = con.execute("SELECT count(*) FROM products").fetchone()
    (p,) = con.execute("SELECT count(*) FROM ports").fetchone()
    (c,) = con.execute("SELECT count(*) FROM columns").fetchone()
    (e,) = con.execute("SELECT count(*) FROM lineage").fetchone()
    shown = os.path.relpath(out)
    print(f"discovery: {n} contracts, {p} ports, {c} columns, {e} lineage edges -> {shown}{os.sep}")
    return 0


def _search(root: Path, term: str) -> int:
    matches = search.find(index.build(root), term)
    if not matches:
        print(f"no output contract matches '{term}'", file=sys.stderr)
        return 1
    for m in matches:
        print(f"{m.id} v{m.version} ({m.status}) {m.name}")
        print(f"  matched: {', '.join(m.matched)}")
    return 0


def _show(root: Path, contract_id: str) -> int:
    con = index.build(root)
    found = cards.versions(con, contract_id)
    if not found:
        print(f"meshkit: no output contract with id '{contract_id}'", file=sys.stderr)
        return 1
    print("\n\n".join(cards.render(cards.card(con, contract_id, v)) for v in found))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "build":
            return _build(args.root, args.out)
        if args.command == "search":
            return _search(args.root, " ".join(args.term))
        return _show(args.root, args.id)
    except index.LoadError as e:
        print(f"meshkit: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
