"""The public entry point: run one product through every contract guarantee (MK-01..MK-30, MK-14).

Pipeline: lint, policies, open the domain database, bind inputs, restricted propagation, build and stage every
contract, close, then audit and publish one contract at a time in file-name order. Any ``GuaranteeBroken``
becomes exit code 1 with one message on stderr; published tables are only ever touched inside
``publish.swap``'s transaction, so they stay unchanged on failure.
"""

import sys
import uuid
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import duckdb
import yaml

from meshkit import acl, audit, gate, inputs, lint, policies, publish, runlog, sandbox
from meshkit.contract import Contract, InputDecl, load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.records import PortResult, RunContext


def run_product(product_dir: Path) -> int:
    """Run the product in ``product_dir`` (``<root>/<domain>/<product>``); 0 when published, 1 on a broken guarantee.

    Anything that is not a ``GuaranteeBroken`` is a meshkit bug: it is recorded as failed and re-raised.
    """
    run = _Run(Product(Path(product_dir).resolve()))
    try:
        run.execute()
    except GuaranteeBroken as e:
        err = (
            e
            if e.product
            else GuaranteeBroken(e.guarantee, e.detail, product=run.product.name, port=e.port, contract=e.contract)
        )
        published, failed = run.fail(err)
        for line in runlog.summary(run.product, published) + runlog.summary(run.product, failed, err):
            print(line)
        print(f"meshkit: {err}", file=sys.stderr)
        return 1
    except Exception as e:
        run.fail(e)
        raise
    for line in runlog.summary(run.product, run.published):
        print(line)
    return 0


class _Run:
    def __init__(self, product: Product) -> None:
        now = datetime.now()
        self.product = product
        self.ctx = RunContext(uuid.uuid4().hex, now, now)
        self.con: duckdb.DuckDBPyConnection | None = None
        self.staged: dict[Path, list[PortResult]] = {}  # contract file -> its staged ports
        self.published: list[PortResult] = []

    # -- the domain database
    def connect(self) -> duckdb.DuckDBPyConnection:
        db = self.product.resolve(f"warehouse/{self.product.domain}.duckdb")
        db.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.con = duckdb.connect(str(db))
        except duckdb.Error as e:
            reason = " ".join(str(e).split())
            raise GuaranteeBroken(
                "storage", f"cannot open {db}: {reason}; is another product running?", product=self.product.name
            ) from e
        return self.con

    def close(self) -> None:
        if self.con is not None:
            self.con.close()
            self.con = None

    # -- the pipeline
    def execute(self) -> None:
        product = self.product
        paths = product.contracts
        if not paths:
            raise GuaranteeBroken("contract lint", f"no contracts/*.odcs.yaml in {product.dir}", product=product.name)
        lint.lint_all(paths)  # MK-01
        contracts = [load(p) for p in paths]
        policies.enforce(product, contracts)  # MK-02, MK-05, MK-21..23, MK-35, MK-36
        outputs = [c for c in contracts if not c.is_acl]

        con = self.connect()
        decls = [d for c in contracts for d in c.inputs()]
        upstream = {d.name: self._upstream(d) for d in decls}
        inputs.bind(con, product, [d for d in decls if not upstream[d.name].is_acl])  # MK-19, 20, 24..27, 33
        for d in decls:
            if upstream[d.name].is_acl:
                acl.bind(con, product, d, self.ctx)  # MK-15..18

        problems = policies.restricted_propagation(outputs, {d.name: (upstream[d.name], d.object) for d in decls})
        if problems:
            raise GuaranteeBroken("restricted propagation", "; ".join(problems), product=product.name)  # MK-28

        with sandbox.prepared(con, product, [d.name for d in decls]) as box:  # MK-34
            for c in outputs:  # build and stage every contract first
                self.staged[c.path] = gate.build_and_stage(con, product, c, self.ctx, box)
        self.close()  # datacontract test opens the file itself

        for c in outputs:  # then audit and publish one at a time, in file-name order
            audit.staged(product, c)  # MK-13
            publish.swap(self.connect(), c)  # MK-06
            self.close()
            self.published += self.staged[c.path]

        runlog.record(self.connect(), product, self.ctx, self.published, "published")
        self.close()

    def _upstream(self, decl: InputDecl) -> Contract:
        path = self.product.resolve(decl.contract)
        if not path.is_file():
            raise GuaranteeBroken(
                "input conformance",
                f"upstream contract not found: {decl.contract}",
                product=self.product.name,
                port=decl.name,
            )
        return load(path)

    # -- failure
    def fail(self, error: object) -> tuple[list[PortResult], list[PortResult]]:
        """Discard staging, log the run (published ports, then failed ones); return both lists for the summary."""
        done = {r.contract.path for r in self.published}
        pending = [c for c in _output_contracts(self.product) if c.path not in done]
        failed = [
            r
            for c in pending
            for r in (
                [replace(r, published_rows=0) for r in self.staged[c.path]]
                if c.path in self.staged
                else _empty_ports(c)
            )
        ]
        if isinstance(error, GuaranteeBroken) and error.guarantee == "storage":
            return self.published, failed  # the database cannot be opened, so there is nowhere to log
        try:
            con = self.con or self.connect()
            for c in pending:
                publish.discard(con, c)
            if self.published:
                runlog.record(con, self.product, self.ctx, self.published, "published")
            runlog.record(con, self.product, self.ctx, failed, "failed", error)
        except (
            GuaranteeBroken,
            duckdb.Error,
        ) as e:  # e.g. the database is locked: the original error is the one to report
            runlog.warn(f"could not record the failed run: {' '.join(str(e).split())}")
        finally:
            self.close()
        return self.published, failed


def _output_contracts(product: Product) -> list[Contract]:
    """The product's output contracts that can be read at all (a contract that cannot be loaded has no ports to log)."""
    outputs = []
    for path in product.contracts:
        try:
            c = load(path)
            if not c.is_acl:
                outputs.append(c)
        except (GuaranteeBroken, ValueError, yaml.YAMLError, OSError):
            continue
    return outputs


def _empty_ports(c: Contract) -> list[PortResult]:
    return [PortResult(f"{c.server.schema_}.{obj.name}", c, 0, 0, 0) for obj in c.objects()]
