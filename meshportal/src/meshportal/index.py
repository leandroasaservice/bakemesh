"""Build the discovery index (door 1): every output contract version, its ports, columns, lineage and run state.

The index is pulled from the mesh, never pushed by products: the contracts under ``<root>/*/*/contracts`` and each
domain file's ``ops.runs``, opened read-only. It is built in a SQLite database, in memory for ``search`` and ``show``
and copied to disk by ``build``. ACL contracts are read to resolve lineage but are not indexed.
"""

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
from meshkit.contract import Contract, is_pii, load
from meshkit.gate import table_name
from meshkit.layout import Product
from meshkit.runlog import warn

RUNS_KEPT = 10

SCHEMA = """
CREATE TABLE products (
    contract_id TEXT NOT NULL, version TEXT NOT NULL, name TEXT, status TEXT, domain TEXT,
    owners TEXT NOT NULL, purpose TEXT, usage TEXT, limitations TEXT, tags TEXT NOT NULL, grants TEXT NOT NULL,
    superseded_by_id TEXT, superseded_by_version TEXT, quarantine_threshold_pct REAL, readme TEXT,
    contract TEXT NOT NULL,
    PRIMARY KEY (contract_id, version)
);
CREATE TABLE ports (
    contract_id TEXT NOT NULL, version TEXT NOT NULL, port TEXT NOT NULL, object TEXT NOT NULL, description TEXT,
    database TEXT, schema TEXT, table_name TEXT, quality_rules INTEGER NOT NULL, position INTEGER NOT NULL,
    PRIMARY KEY (contract_id, version, port)
);
CREATE TABLE columns (
    contract_id TEXT NOT NULL, version TEXT NOT NULL, port TEXT NOT NULL, "column" TEXT NOT NULL,
    position INTEGER NOT NULL, logical_type TEXT, classification TEXT, pii INTEGER NOT NULL, tags TEXT NOT NULL,
    description TEXT,
    PRIMARY KEY (contract_id, version, port, "column")
);
CREATE TABLE lineage (
    consumer_id TEXT NOT NULL, consumer_version TEXT NOT NULL, input_name TEXT NOT NULL,
    upstream_id TEXT, upstream_version TEXT, upstream_port TEXT, access TEXT NOT NULL,
    PRIMARY KEY (consumer_id, consumer_version, input_name)
);
CREATE TABLE status (
    contract_id TEXT NOT NULL, version TEXT NOT NULL, port TEXT NOT NULL,
    last_status TEXT, last_finished_at TEXT, last_published_rows INTEGER, last_quarantined_rows INTEGER,
    last_published_at TEXT, freshness TEXT NOT NULL, freshness_detail TEXT NOT NULL, frequency TEXT,
    as_of TEXT NOT NULL,
    PRIMARY KEY (contract_id, version, port)
);
CREATE TABLE runs (
    contract_id TEXT NOT NULL, version TEXT NOT NULL, port TEXT NOT NULL, run_id TEXT, status TEXT,
    started_at TEXT, finished_at TEXT, published_rows INTEGER, quarantined_rows INTEGER
);
CREATE TABLE domains (domain TEXT NOT NULL PRIMARY KEY, readme TEXT, description TEXT);
CREATE VIRTUAL TABLE search USING fts5(
    contract_id, version UNINDEXED, name, purpose, usage, limitations, tags, ports, port_descriptions, columns,
    column_descriptions, column_tags, tokenize='porter unicode61'
);
CREATE VIRTUAL TABLE temp.items USING fts5(product UNINDEXED, label UNINDEXED, text, tokenize='porter unicode61');
"""

# The searched fields, in the order of the ``search`` columns after ``contract_id`` and ``version``.
FIELDS = (
    "name", "purpose", "usage", "limitations", "tags", "ports", "port_descriptions", "columns",
    "column_descriptions", "column_tags",
)  # fmt: skip


class LoadError(Exception):
    """A contract file that cannot be loaded; ``path`` is relative to the mesh root."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"cannot load {path}: {reason}")
        self.path = path
        self.reason = reason


def semver(version: str | None) -> tuple:
    """Sort key for a version: numeric parts compare as numbers, so 2.0.0 sorts before 10.0.0."""
    return tuple(int(p) if p.isdigit() else -1 for p in re.split(r"[.+-]", version or ""))


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _stamp(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat(sep=" ", timespec="seconds")


def load_contracts(root: Path) -> dict[Path, Contract]:
    """Every contract under ``<root>/*/*/contracts``, by resolved path; a file that cannot be loaded raises ``LoadError``."""
    found = {}
    for path in sorted(root.glob("*/*/contracts/*.odcs.yaml")):
        found[path.resolve()] = _load(root, path)
    return found


def _load(root: Path, path: Path) -> Contract:
    try:
        c = load(path.resolve())
        c.is_acl  # noqa: B018 - an output contract needs exactly one server (MK-35)
    except Exception as e:
        rel = _rel(root, path) if path.is_relative_to(root) else str(path)
        raise LoadError(rel, " ".join(str(e).split())) from e
    return c


def owners(c: Contract) -> list[str]:
    """The ``team`` members with role ``owner``, from the list form or the object form."""
    team = c.odcs.team
    members = (team if isinstance(team, list) else team.members if team else None) or []
    return [m.username for m in members if m.role == "owner"]


def build(root: Path, now: datetime | None = None) -> sqlite3.Connection:
    """The whole index in an in-memory SQLite database; ``now`` is the time freshness is judged at."""
    root = root.resolve()
    now = now or datetime.now()
    contracts = load_contracts(root)
    outputs = sorted((c for c in contracts.values() if not c.is_acl), key=lambda c: (c.id, semver(c.version)))
    con = sqlite3.connect(":memory:")
    con.executescript(SCHEMA)
    for c in outputs:
        _insert_contract(con, root, c, contracts)
    for c in outputs:
        _insert_lineage(con, root, c, contracts)
    _insert_status(con, root, outputs, now)
    _insert_domains(con, root, outputs)
    con.commit()
    return con


def _insert_contract(con: sqlite3.Connection, root: Path, c: Contract, contracts: dict[Path, Contract]) -> None:
    d = c.odcs.description
    successor = contracts.get((root / c.superseded_by).resolve()) if c.superseded_by else None
    readme = c.path.parents[1] / "README.md"
    grants = [r.role for r in c.odcs.roles or [] if r.access == "restricted"]
    cur = con.execute(
        "INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            c.id, c.version, c.odcs.name, c.status, c.domain, json.dumps(owners(c)),
            d.purpose if d else None, d.usage if d else None, d.limitations if d else None,
            json.dumps(c.odcs.tags or []), json.dumps(grants),
            successor.id if successor else None, successor.version if successor else None, c.threshold_pct,
            _rel(root, readme) if readme.is_file() else None, _rel(root, c.path),
        ],
    )  # fmt: skip
    rowid = cur.lastrowid
    items = [("contract_id", "id", c.id), ("name", "name", c.odcs.name)]
    items += [(f, f, getattr(d, f, None)) for f in ("purpose", "usage", "limitations")]
    items.append(("tags", "tags", " ".join(c.odcs.tags or [])))
    server = c.server
    for position, obj in enumerate(c.objects()):
        port = f"{server.schema_}.{obj.name}"
        con.execute(
            "INSERT INTO ports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [c.id, c.version, port, obj.name, obj.description, server.database, server.schema_, table_name(obj),
             len(obj.quality or []), position],
        )  # fmt: skip
        items += [("ports", f"port {obj.name}", obj.name), ("port_descriptions", f"port {obj.name} description",
                  obj.description)]  # fmt: skip
        for i, p in enumerate(obj.properties or []):
            con.execute(
                "INSERT INTO columns VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [c.id, c.version, port, p.name, i, p.logicalType, p.classification, int(is_pii(p)),
                 json.dumps(p.tags or []), p.description],
            )  # fmt: skip
            items += [
                ("columns", f"column {p.name}", p.name),
                ("column_descriptions", f"column {p.name} description", p.description),
                ("column_tags", f"column {p.name} tags", " ".join(p.tags or [])),
            ]
    _index_text(con, rowid, c, items)


def _insert_domains(con: sqlite3.Connection, root: Path, outputs: list[Contract]) -> None:
    """One row per domain that holds an output contract: its ``<domain>/README.md`` and that README's first paragraph."""
    for domain in sorted({c.domain for c in outputs if c.domain}):
        readme = root / domain / "README.md"
        if readme.is_file():
            text = readme.read_text(encoding="utf-8-sig", errors="replace")
            con.execute("INSERT INTO domains VALUES (?, ?, ?)", [domain, _rel(root, readme), first_paragraph(text)])
        else:
            con.execute("INSERT INTO domains VALUES (?, NULL, NULL)", [domain])


# A line that starts a Markdown block other than a paragraph: a heading, a fence, a list item, a quote, a table, HTML.
NOT_PROSE = re.compile(r"^(#|```|~~~|[-*+]\s|\d+[.)]\s|>|\||<)")
SETEXT = re.compile(r"^(=+|-+)$")


def _after_title(lines: list[str]) -> int:
    """The index of the first line after the title: a ``# `` line, or a line underlined with ``=`` or ``-``."""
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].startswith("# "):
        return i + 1
    if i + 1 < len(lines) and lines[i].strip() and SETEXT.match(lines[i + 1].strip()):
        return i + 2
    return i


def first_paragraph(markdown: str) -> str | None:
    """The first paragraph after the title, its lines joined with single spaces and its Markdown as written.

    Headings, lists, quotes, tables, HTML and fenced code before it are skipped; a README with no paragraph gives
    ``None``. The title is a ``# `` line or a line underlined with ``=``.
    """
    lines = markdown.splitlines()
    fence = None  # inside fenced code: the fence that closes it
    skipping = False  # inside a block that is not a paragraph, up to the next blank line
    paragraph: list[str] = []
    for raw in lines[_after_title(lines) :]:
        line = raw.strip()
        if fence:
            fence = None if line.startswith(fence) else fence
        elif not line:
            if paragraph:
                break
            skipping = False
        elif line.startswith(("```", "~~~")) or NOT_PROSE.match(line) or SETEXT.match(line):
            if paragraph:
                break
            if line.startswith(("```", "~~~")):
                fence = line[:3]
            else:
                skipping = True
        elif paragraph or not (skipping or raw[0].isspace()):
            paragraph.append(line)
    return " ".join(paragraph) or None


def _index_text(con: sqlite3.Connection, rowid: int, c: Contract, items: list[tuple[str, str, str | None]]) -> None:
    """One ``search`` row per contract version, and one ``temp.items`` row per field value (for ``matched``)."""
    text = {f: [] for f in ("contract_id", *FIELDS)}
    for field, label, value in items:
        if value and value.strip():
            text[field].append(value)
            con.execute("INSERT INTO temp.items (product, label, text) VALUES (?, ?, ?)", [rowid, label, value])
    con.execute(
        f"INSERT INTO search (rowid, contract_id, version, {', '.join(FIELDS)}) VALUES ({', '.join('?' * 13)})",
        [rowid, "\n".join(text["contract_id"]), c.version, *("\n".join(text[f]) for f in FIELDS)],
    )


def _insert_lineage(con: sqlite3.Connection, root: Path, c: Contract, contracts: dict[Path, Contract]) -> None:
    consumer = Product(c.path.parents[1])
    for decl in c.inputs():
        path = (root / decl.contract).resolve()
        if path not in contracts and not path.is_file():
            raise LoadError(_rel(root, c.path), f"input {decl.name!r} reads {decl.contract}, which does not exist")
        up = contracts.get(path) or _load(root, root / decl.contract)
        if up.is_acl:
            port, access = decl.object, "acl"
        else:
            port = f"{up.server.schema_}.{decl.object}"
            clear = up.domain == consumer.domain or up.grants_restricted(f"{consumer.domain}.{consumer.name}")
            access = "clear" if clear else "hashed"
        con.execute(
            "INSERT INTO lineage VALUES (?, ?, ?, ?, ?, ?, ?)",
            [c.id, c.version, decl.name, up.id, up.version, port, access],
        )


@dataclass
class _Domain:
    """What one domain file says about runs: ``state`` is ``absent``, ``unreadable`` or ``read``."""

    state: str
    con: duckdb.DuckDBPyConnection | None = None
    has_runs: bool = False


def _open(root: Path, database: str) -> _Domain:
    path = root / database
    if not path.exists():
        return _Domain("absent")
    try:
        con = duckdb.connect(str(path), read_only=True)
        (n,) = con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'ops' AND table_name = 'runs'"
        ).fetchone()
    except duckdb.Error as e:
        warn(f"cannot read {database}: {' '.join(str(e).split())}")
        return _Domain("unreadable")
    return _Domain("read", con, bool(n))


def _insert_status(con: sqlite3.Connection, root: Path, outputs: list[Contract], now: datetime) -> None:
    domains: dict[str, _Domain] = {}
    try:
        for c in outputs:
            database = c.server.database
            if database not in domains:
                domains[database] = _open(root, database)
            for port, in con.execute(
                "SELECT port FROM ports WHERE contract_id = ? AND version = ? ORDER BY position", [c.id, c.version]
            ).fetchall():  # fmt: skip
                _insert_port_status(con, c, port, domains[database], now)
    finally:
        for d in domains.values():
            if d.con is not None:
                d.con.close()


def _insert_port_status(con: sqlite3.Connection, c: Contract, port: str, domain: _Domain, now: datetime) -> None:
    runs, last_published = [], None
    if domain.has_runs:
        key = [c.id, c.version, port]
        runs = domain.con.execute(
            "SELECT run_id, status, started_at, finished_at, published_rows, quarantined_rows FROM ops.runs "
            "WHERE contract_id = ? AND contract_version = ? AND port = ? "
            f"ORDER BY finished_at DESC NULLS LAST, run_id DESC LIMIT {RUNS_KEPT}",
            key,
        ).fetchall()
        (last_published,) = domain.con.execute(
            "SELECT max(finished_at) FROM ops.runs "
            "WHERE contract_id = ? AND contract_version = ? AND port = ? AND status = 'published'",
            key,
        ).fetchone()
    for run_id, status, started, finished, published, quarantined in runs:
        con.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [c.id, c.version, port, run_id, status, _stamp(started), _stamp(finished), published, quarantined],
        )
    last = runs[0] if runs else (None,) * 6
    verdict, detail = freshness(c, last_published, now, readable=domain.state != "unreadable")
    sla = _sla(c)
    con.execute(
        "INSERT INTO status VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [c.id, c.version, port, None if verdict == "unknown" else last[1], _stamp(last[3]), last[4], last[5],
         _stamp(last_published), verdict, detail, f"{sla.value} {sla.unit}" if sla else None, _stamp(now)],
    )  # fmt: skip


def _sla(c: Contract):
    return next((s for s in c.odcs.slaProperties or [] if s.property == "frequency"), None)


def age(delta: timedelta) -> str:
    """An age in whole days, hours or minutes, rounded down, as MK-33 words it."""
    if delta >= timedelta(days=1):
        return f"{delta.days} days"
    if delta >= timedelta(hours=1):
        return f"{delta // timedelta(hours=1)} hours"
    return f"{delta // timedelta(minutes=1)} minutes"


def freshness(c: Contract, last_published: datetime | None, now: datetime, readable: bool = True) -> tuple[str, str]:
    """The port's verdict (``fresh``, ``stale``, ``no sla``, ``never published`` or ``unknown``) and its full text."""
    if not readable:
        return "unknown", "unknown"
    if last_published is None:
        return "never published", "never published"
    promise = c.frequency
    if promise is None:
        return "no sla", "no sla"
    if now - last_published <= promise:
        return "fresh", "fresh"
    sla = _sla(c)
    return "stale", f"stale (last published {age(now - last_published)} ago, promised every {sla.value} {sla.unit})"
