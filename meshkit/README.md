# meshkit

meshkit is the platform library of the bakemesh data mesh. It runs one data product: it reads the
product's [ODCS](https://bitol-io.github.io/open-data-contract-standard/) data contracts, builds the
tables they describe with the product's own SQL, checks every row and table against the contracts on
DuckDB, and publishes only what passes. A domain team writes contracts and SQL; meshkit does all the
checking, so no domain contains a line of contract-enforcement code.

```python
# <mesh root>/<domain>/<product>/run.py
from pathlib import Path

import meshkit

if __name__ == "__main__":
    raise SystemExit(meshkit.run_product(Path(__file__).parent))
```

`run_product` returns `0` when every contract of the product was published and `1` when a contract
guarantee was broken. In that case it prints one line naming the product, port, contract and
guarantee, and leaves the published tables as they were.

## What it guarantees

- **Conformance**: the published tables have exactly the contract's columns, in the declared type families.
- **Row quarantine**: rows that break a row rule (`required`, bounds, `pattern`) are set aside with the
  reason, and the rest are published. A circuit breaker fails the run when too many rows are set aside.
- **Keys and quality**: duplicate `unique` or primary-key values fail the run, and so do the contract's
  own `quality` checks (run by `datacontract test`).
- **Atomic publish**: a contract's tables are replaced in one transaction, after a Write-Audit-Publish
  cycle through a staging schema.
- **Contract-only reads**: a product reads another product only through that product's contract, and
  reads an external CSV only through a contract it owns (an anti-corruption layer). Its transform runs
  in a sandbox that holds only the declared inputs and the domain's operational schemas, so a read of
  anything else fails the run.
- **Governance**: ownership, domain placement, classification, primary keys, PII tagged and
  `restricted`, `restricted` columns hashed for other domains unless the producer grants them, and
  `restricted` carried through to republished columns.
- **Lifecycle**: warnings for deprecated or stale upstreams, failure on retired ones, and a check that
  fails a breaking contract change shipped without a major version bump.
- **Run log**: every run, published or failed, is recorded per table in `ops.runs`.

## Documentation

**Using meshkit**, if you build a data product on it:

- [User guide](docs/user/README.md): setting up a product, running it, every feature and the contract
  field that turns it on, reading the output, inspecting runs and quarantine, and troubleshooting by
  guarantee name.
- [Contract reference](../docs/contracts.md) (mesh docs): every contract field meshkit reads, its
  edge cases, and the guarantee it triggers.

**Changing meshkit**, if you maintain it:

| Page                                         | What it covers                                                                                                              |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| [Overview](docs/developer/README.md)         | Design approach, module map, layering, and the order to read the code in                                                    |
| [Objects](docs/developer/objects.md)         | Every class and record, its fields, the ODCS and datacontract-cli types it wraps, who creates and reads it                  |
| [Protocols](docs/developer/protocols.md)     | The implicit agreements between modules: connection, relations passed by name, rules to SQL, errors, naming, paths, results |
| [Pipeline](docs/developer/pipeline.md)       | A run, function by function: the call graph, each step's internals, lifecycles, the failure path, the database objects      |
| [Maintaining](docs/developer/maintaining.md) | Invariants, the datacontract-cli behaviours the code relies on, how to make common changes, the test suites                 |

The requirements behind the code (the `MK-xx` ids cited in docstrings) are in
[.specs/features/meshkit/spec.md](../.specs/features/meshkit/spec.md). How the Bakehouse mesh uses
meshkit is in [docs/architecture.md](../docs/architecture.md).

## Package layout

```text
meshkit/
  pyproject.toml          Python >= 3.12; datacontract-cli[duckdb] >=1.2.2,<1.3 (brings DuckDB), pyyaml
  src/meshkit/            the library: one public function, run_product, plus python -m meshkit.versioning
  tests/unit/             pure logic, no database
  tests/integration/      one module at a time against real DuckDB files and datacontract-cli
  tests/e2e/              run_product on a two-domain mini-mesh
  docs/user/              for product teams
  docs/developer/         for maintainers
```

## Commands

meshkit is not published to any package index: clone this repository and install it from the clone,
as a member of the uv workspace (see [Add meshkit to your domain package](docs/user/README.md#add-meshkit-to-your-domain-package)).
From the mesh root:

```sh
uv sync --all-packages                                # install (or: task setup)
uv run pytest meshkit/tests -q                        # meshkit's tests
uv run python -m meshkit.versioning --ref main        # breaking-change check (or: task breaking)
```

## License

AGPL-3.0-only, see [LICENSE](../LICENSE).
