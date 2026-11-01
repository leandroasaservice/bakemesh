"""A product card: everything the index knows about one output contract version, read back from the index.

``card`` returns the facts as plain data, used by ``show`` (``render``) and by the portal page alike.
"""

import json
import sqlite3

from meshportal.index import semver

ACCESS_SENTENCE = "Other domains read these columns as SHA-256 digests; ask {owner} for a roles grant."
SUFFIX = {
    "hashed": "(restricted columns hashed)",
    "clear": "(restricted columns in clear)",
    "acl": "(external feed, ACL)",
}


def _rows(con: sqlite3.Connection, sql: str, args=()) -> list[dict]:
    cur = con.execute(sql, args)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def versions(con: sqlite3.Connection, contract_id: str) -> list[str]:
    found = [v for (v,) in con.execute("SELECT version FROM products WHERE contract_id = ?", [contract_id])]
    return sorted(found, key=semver)


def keys(con: sqlite3.Connection) -> list[tuple[str, str]]:
    """Every (id, version) in the index, by domain, then id, then version."""
    rows = con.execute("SELECT domain, contract_id, version FROM products").fetchall()
    return [(i, v) for _, i, v in sorted(rows, key=lambda r: (r[0] or "", r[1], semver(r[2])))]


def _restricted(con: sqlite3.Connection, cid: str, version: str, port: str | None = None) -> list[str]:
    sql = "SELECT DISTINCT \"column\" FROM columns WHERE contract_id = ? AND version = ? AND classification = 'restricted'"
    args = [cid, version]
    if port is not None:
        sql += " AND port = ?"
        args.append(port)
    return [c for (c,) in con.execute(sql + " ORDER BY port, position", args)]


def _indexed(con: sqlite3.Connection, cid: str, version: str) -> bool:
    return (
        con.execute("SELECT 1 FROM products WHERE contract_id = ? AND version = ?", [cid, version]).fetchone()
        is not None
    )


def card(con: sqlite3.Connection, cid: str, version: str) -> dict:
    [p] = _rows(con, "SELECT * FROM products WHERE contract_id = ? AND version = ?", [cid, version])
    tags = json.loads(p["tags"])
    out = {
        "key": f"{cid}@{version}",
        "id": cid,
        "version": version,
        "name": p["name"],
        "status": p["status"],
        "domain": p["domain"],
        "owners": json.loads(p["owners"]),
        "purpose": p["purpose"],
        "usage": p["usage"],
        "limitations": p["limitations"],
        "tags": tags,
        "readme": p["readme"],
        "contract": p["contract"],
        "threshold": p["quarantine_threshold_pct"],
        "documentation": {"usage": bool(p["usage"]), "limitations": bool(p["limitations"]), "tags": bool(tags)},
        "ports": [
            _port(con, p, port)
            for port in _rows(
                con, "SELECT * FROM ports WHERE contract_id = ? AND version = ? ORDER BY position", [cid, version]
            )
        ],  # fmt: skip
        "reads": _reads(con, cid, version),
        "read_by": _read_by(con, cid, version),
    }
    out["pii"] = any(col["pii"] for port in out["ports"] for col in port["columns"])
    out["superseded_by"] = None
    if p["status"] == "deprecated" and p["superseded_by_id"]:
        sid, sver = p["superseded_by_id"], p["superseded_by_version"]
        out["superseded_by"] = {
            "id": sid,
            "version": sver,
            "key": f"{sid}@{sver}" if _indexed(con, sid, sver) else None,
        }
        out["still_read_by"] = sorted({r["consumer_id"] for r in out["read_by"]})
    restricted = _restricted(con, cid, version)
    out["access"] = None
    if restricted:
        owner = ", ".join(out["owners"]) or "the owner"
        out["access"] = {
            "columns": restricted,
            "granted": json.loads(p["grants"]),
            "sentence": ACCESS_SENTENCE.format(owner=owner),
        }
    return out


def _port(con: sqlite3.Connection, p: dict, port: dict) -> dict:
    key = [p["contract_id"], p["version"], port["port"]]
    columns = _rows(
        con,
        'SELECT "column" AS name, logical_type, classification, pii, tags, description FROM columns '
        "WHERE contract_id = ? AND version = ? AND port = ? ORDER BY position",
        key,
    )
    for c in columns:
        c["pii"] = bool(c["pii"])
        c["tags"] = json.loads(c["tags"])
    [status] = _rows(con, "SELECT * FROM status WHERE contract_id = ? AND version = ? AND port = ?", key)
    domain = p["domain"]
    return {
        "port": port["port"],
        "object": port["object"],
        "description": port["description"],
        "database": port["database"],
        "schema": port["schema"],
        "table": port["table_name"],
        "quality_rules": port["quality_rules"],
        "columns": columns,
        "status": {
            k: status[k]
            for k in (
                "last_status",
                "last_finished_at",
                "last_published_rows",
                "last_quarantined_rows",
                "last_published_at",
                "freshness",
                "freshness_detail",
                "frequency",
                "as_of",
            )
        },  # fmt: skip
        "runs": _rows(
            con,
            "SELECT run_id, status, started_at, finished_at, published_rows, quarantined_rows FROM runs "
            "WHERE contract_id = ? AND version = ? AND port = ? ORDER BY rowid",
            key,
        ),
        "inputs_entry": f"- name: {port['object']}\n  contract: {p['contract']}\n  object: {port['object']}",
        "query": (
            f"ATTACH '{port['database']}' AS {domain} (READ_ONLY); "
            f"SELECT * FROM {domain}.{port['schema']}.{port['table_name']} LIMIT 10;"
        ),
    }


def _reads(con: sqlite3.Connection, cid: str, version: str) -> list[dict]:
    reads = _rows(
        con,
        "SELECT input_name, upstream_id, upstream_version, upstream_port, access FROM lineage "
        "WHERE consumer_id = ? AND consumer_version = ? ORDER BY rowid",
        [cid, version],
    )
    for r in reads:
        indexed = r["access"] != "acl" and _indexed(con, r["upstream_id"], r["upstream_version"])
        r["key"] = f"{r['upstream_id']}@{r['upstream_version']}" if indexed else None
        has_restricted = indexed and _restricted(con, r["upstream_id"], r["upstream_version"], r["upstream_port"])
        r["suffix"] = SUFFIX["acl"] if r["access"] == "acl" else SUFFIX[r["access"]] if has_restricted else None
    return reads


def _read_by(con: sqlite3.Connection, cid: str, version: str) -> list[dict]:
    rows = _rows(
        con,
        "SELECT consumer_id, consumer_version, input_name FROM lineage WHERE upstream_id = ? AND upstream_version = ?",
        [cid, version],
    )
    rows.sort(key=lambda r: (r["consumer_id"], semver(r["consumer_version"]), r["input_name"]))
    for r in rows:
        r["key"] = f"{r['consumer_id']}@{r['consumer_version']}"
    return rows


def _check(present) -> str:
    return "✓" if present else "✗"


def _run_line(run: dict) -> str:
    return f"{run['status']} {run['finished_at']}  {run['published_rows']} published, {run['quarantined_rows']} quarantined"


def render(c: dict) -> str:
    """The card as terminal text."""
    lines = [f"{c['id']} v{c['version']} ({c['status']}) {c['name']}"]
    lines.append(f"  domain: {c['domain']}    owner: {', '.join(c['owners']) or 'none'}")
    for f in ("purpose", "usage", "limitations"):
        lines.append(f"  {f}: {c[f] or '-'}")
    lines.append(f"  tags: {', '.join(c['tags']) or '-'}")
    doc = c["documentation"]
    lines.append(f"  documentation: usage {_check(doc['usage'])}  limitations {_check(doc['limitations'])}  "
                 f"tags {_check(doc['tags'])}")  # fmt: skip
    lines.append(f"  readme: {c['readme'] or '-'}")
    lines.append(f"  contract: {c['contract']}")
    lines.append(f"  quarantine threshold: {c['threshold']:g}%")
    for port in c["ports"]:
        lines += _render_port(port)
    lines.append("  Reads:" if c["reads"] else "  Reads: none")
    for r in c["reads"]:
        suffix = f" {r['suffix']}" if r["suffix"] else ""
        lines.append(f"    {r['input_name']}: {r['upstream_id']} v{r['upstream_version']} {r['upstream_port']}{suffix}")
    lines.append("  Read by:" if c["read_by"] else "  Read by: none")
    for r in c["read_by"]:
        lines.append(f"    {r['consumer_id']} v{r['consumer_version']} as {r['input_name']}")
    if c["access"]:
        a = c["access"]
        lines.append(f"  Access: restricted columns {', '.join(a['columns'])}")
        lines.append(f"    granted in clear to: {', '.join(a['granted']) or 'no product'}")
        lines.append(f"    {a['sentence']}")
    if c["superseded_by"]:
        s = c["superseded_by"]
        lines.append(f"  Superseded by {s['id']} v{s['version']}")
        lines.append(f"  Still read by: {', '.join(c['still_read_by']) or 'none'}")
    return "\n".join(lines)


def _render_port(port: dict) -> list[str]:
    s = port["status"]
    lines = [f"  Port {port['port']}: {port['database']} {port['schema']}.{port['table']}"]
    if port["description"]:
        lines.append(f"    {port['description']}")
    lines.append("    columns:")
    for col in port["columns"]:
        pii = "  pii" if col["pii"] else ""
        lines.append(f"      {col['name']}  {col['logical_type']}  {col['classification']}{pii}")
    lines.append(f"    quality rules: {port['quality_rules']}")
    if s["freshness"] == "unknown":
        lines.append("    last run: unknown")
    elif s["last_status"] is None:
        lines.append("    last run: no runs yet")
    else:
        lines.append(f"    last run: {s['last_status']} {s['last_finished_at']}  {s['last_published_rows']} published, "
                     f"{s['last_quarantined_rows']} quarantined")  # fmt: skip
        lines.append(f"    last published: {s['last_published_at'] or 'never'}")
    lines.append(f"    freshness: {s['freshness_detail']}")
    if port["runs"]:
        lines.append(f"    last {len(port['runs'])} runs:")
        lines += [f"      {_run_line(r)}" for r in port["runs"]]
    elif s["freshness"] != "unknown":
        lines.append("    runs: no runs yet")
    lines.append("    use it in a contract's inputs:")
    lines += [f"      {line}" for line in port["inputs_entry"].splitlines()]
    lines.append(f"    query: {port['query']}")
    return lines
