"""Shared fixtures: the real mesh, a small mesh built in ``tmp_path``, the CLI, and Node running the page's scripts.

Tests that read the real mesh (``ROOT``) need its warehouse: ``task test`` and the ``Run portal`` group build it with
``task up`` first. The CLI is always run as ``python -m meshportal`` in a subprocess, the way the ``task`` wrappers
run it.
"""

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
VOID = {"meta", "link", "br", "img", "input", "hr"}
SCRIPTS = ("portal-unicode61", "portal-search", "portal-filters", "portal-graph")


def run_cli(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "meshportal", *args], cwd=cwd, capture_output=True, text=True)


@pytest.fixture
def cli():
    return run_cli


# --- a small mesh --------------------------------------------------------------------------------------------------


class Mesh:
    """A mesh root in ``tmp_path``: contracts written as YAML, runs written into each domain's ``ops.runs``."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @staticmethod
    def contract(cid: str, domain: str, schema: str, objects: list[dict], **extra) -> dict:
        """An output contract: one DuckDB server in ``warehouse/<domain>.duckdb``, a purpose, an owner."""
        doc = {
            "apiVersion": "v3.1.0", "kind": "DataContract", "id": cid, "name": cid.split(".")[-1].title(),
            "version": "1.0.0", "status": "active", "domain": domain,
            "description": {"purpose": f"The {cid} product."},
            "team": [{"username": f"{domain}-team", "role": "owner"}],
            "servers": [{"server": "local", "type": "duckdb", "database": f"warehouse/{domain}.duckdb", "schema": schema}],
            "schema": objects,
        }  # fmt: skip
        doc.update(extra)
        return doc

    @staticmethod
    def obj(name: str, *props: dict, **extra) -> dict:
        return {"name": name, "physicalName": name, "properties": list(props), **extra}

    @staticmethod
    def prop(name: str, logical: str = "string", classification: str = "public", **extra) -> dict:
        return {"name": name, "logicalType": logical, "classification": classification, "description": f"The {name}.",
                **extra}  # fmt: skip

    def write(self, rel: str, doc: dict) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(doc, sort_keys=False))
        return path

    def add(self, domain: str, product: str, file: str, doc: dict) -> Path:
        return self.write(f"{domain}/{product}/contracts/{file}", doc)

    def runs(self, domain: str, *rows: tuple) -> None:
        """Append ``(contract_id, version, port, status, finished_at, published, quarantined)`` rows."""
        db = self.root / "warehouse" / f"{domain}.duckdb"
        db.parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(str(db))
        con.execute("CREATE SCHEMA IF NOT EXISTS ops")
        con.execute(
            "CREATE TABLE IF NOT EXISTS ops.runs (run_id VARCHAR, product VARCHAR, port VARCHAR, contract_id VARCHAR, "
            "contract_version VARCHAR, started_at TIMESTAMP, finished_at TIMESTAMP, input_rows BIGINT, "
            "published_rows BIGINT, quarantined_rows BIGINT, status VARCHAR, error VARCHAR)"
        )
        for i, (cid, version, port, status, finished, published, quarantined) in enumerate(rows):
            con.execute(
                "INSERT INTO ops.runs VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, NULL)",
                [f"r{finished.isoformat()}-{i}", cid.split(".")[-1], port, cid, version, finished, finished,
                 published, quarantined, status],
            )  # fmt: skip
        con.close()


@pytest.fixture
def mesh(tmp_path) -> Mesh:
    return Mesh(tmp_path / "mesh")


# --- the real mesh's page under Node -------------------------------------------------------------------------------


def page_parts(html: str) -> tuple[dict, dict[str, str]]:
    """The page's embedded data and the text of its DOM-free scripts, as the browser receives them."""
    found = dict(re.findall(r'<script id="([\w-]+)"[^>]*>(.*?)</script>', html, re.DOTALL))
    return json.loads(found["portal-data"]), {name: found[name] for name in SCRIPTS}


NODE_RUNNER = """
const fs = require("fs"), vm = require("vm");
const job = JSON.parse(fs.readFileSync(0, "utf8"));
const ctx = { TextEncoder, TextDecoder, console };
vm.createContext(ctx);
for (const code of job.scripts) vm.runInContext(code, ctx);
ctx.DATA = job.data;
const result = vm.runInContext("(() => {" + job.body + "})()", ctx);
process.stdout.write(JSON.stringify(result === undefined ? null : result));
"""


class PageScripts:
    """Runs a JavaScript function body with the page's scripts loaded and ``DATA`` set to its embedded data."""

    def __init__(self, html: str) -> None:
        self.data, self.scripts = page_parts(html)

    def run(self, body: str, data: dict | None = None):
        node = shutil.which("node")
        assert node, "Node.js (v18 or newer) must be on PATH: the portal search parity test needs it (door 5)"
        job = {"scripts": list(self.scripts.values()), "data": self.data if data is None else data, "body": body}
        proc = subprocess.run([node, "-e", NODE_RUNNER], input=json.dumps(job), capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)


@pytest.fixture
def page_of():
    """``page_of(html)`` runs the scripts of another built page, e.g. one built from a small mesh."""
    return PageScripts


@pytest.fixture(scope="session")
def built_mesh(tmp_path_factory) -> Path:
    """``build`` of the real mesh into a temporary folder; returns that folder."""
    out = tmp_path_factory.mktemp("discovery")
    proc = run_cli("build", "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    return out


@pytest.fixture(scope="session")
def page_html(built_mesh) -> str:
    return (built_mesh / "index.html").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def page(page_html) -> PageScripts:
    return PageScripts(page_html)


@pytest.fixture
def at():
    """A fixed build time for freshness tests."""
    return datetime(2026, 11, 1, 12, 0, 0)


# --- a small HTML tree, for the markup the page's scripts return ---------------------------------------------------
# test_portal_page.py keeps its own copy: its card tests are frozen as discoverability left them (lineage-graph C39).


class Node:
    def __init__(self, tag: str, attrs: dict) -> None:
        self.tag, self.attrs, self.children = tag, attrs, []

    def raw(self) -> str:
        return "".join(c if isinstance(c, str) else c.raw() for c in self.children)

    def text(self) -> str:
        return " ".join(self.raw().split())

    def classes(self) -> list[str]:
        return (self.attrs.get("class") or "").split()

    def find_all(self, tag: str | None = None, cls: str | None = None) -> list["Node"]:
        found = []
        for c in self.children:
            if isinstance(c, Node):
                if (tag is None or c.tag == tag) and (cls is None or cls in c.classes()):
                    found.append(c)
                found += c.find_all(tag, cls)
        return found

    def find(self, tag: str | None = None, cls: str | None = None) -> "Node":
        [only] = self.find_all(tag, cls)
        return only


class Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = Node("#root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse(html: str) -> Node:
    tree = Tree()
    tree.feed(html)
    tree.close()
    return tree.root


@pytest.fixture(scope="session")
def html():
    """``html(text)`` parses markup into a tree of ``Node``: ``find``, ``find_all``, ``text``, ``raw``, ``attrs``."""
    return parse
