# meshportal

The mesh experience plane: the tool people use to find the mesh's data products by what they are for.
[meshkit](../meshkit/README.md) is the data product experience plane, the library each domain installs and
runs. meshportal is for people. No product run needs it, and no product imports it.

It reads every output contract and each domain's `ops.runs` log, read-only, and builds two things in
`discovery/`: a SQLite index you can search from the terminal or open with any SQLite tool, and a
one-page portal you open in a browser. ACL contracts are left out: they are consumer-owned and never
published. meshportal reuses only meshkit's public API (`contract.load`, `Contract.inputs()`,
`Contract.grants_restricted`, `Contract.frequency`) and adds no third-party Python dependency: the index
is written with the standard library's `sqlite3`, which ships with FTS5. The decision is AD-012 and AD-013
in [`.specs/STATE.md`](../.specs/STATE.md).

A product is found by the words in its contract: the id, name and `description` (`purpose`, `usage`,
`limitations`), the contract `tags`, and each port's and column's name, description and tags. MK-37 and
MK-38 refuse a product without a purpose or with an undescribed column, so there is always something to
find ([governance](../docs/governance.md#discoverability)).

## The commands

Run them from the repository root, after `task up`.

| Command              | What it does                                                                                    |
| -------------------- | ----------------------------------------------------------------------------------------------- |
| `task discover`      | Builds `discovery/index.sqlite` and `discovery/index.html`. `task run`, so `task up`, ends here |
| `task find -- WORDS` | Lists the output contracts that match every word, best match first                              |
| `task show -- ID`    | Prints the card of a contract id, one per version, oldest first                                 |
| `task portal`        | Runs `task discover`, then opens the portal page in your default browser                        |

```text
$ task discover
discovery: 11 contracts, 14 ports, 83 columns, 18 lineage edges -> discovery/

$ task find -- email
marketing.campaign_audience v1.0.0 (active) Campaign audience
  matched: purpose, usage, column email, column email description
ordering.customers v1.0.0 (active) Customers
  matched: limitations, column email, column email description
```

`find` prints one line per matching contract version: `<id> v<version> (<status>) <name>`, then the
fields that matched. Words are matched case-insensitively, with porter stemming (`customer` finds
`customers`), and punctuation is treated as plain words. Deprecated versions are listed with their
status. `show` prints the facts a reader needs before building on a product:

```text
$ task show -- ordering.customers
ordering.customers v1.0.0 (active) Customers
  domain: ordering    owner: ordering-team
  purpose: One row per customer who has bought at a till: ...
  ...
  Port customers.customers: warehouse/ordering.duckdb customers.customers
    columns:
      customer_id  integer  internal
      first_name  string  restricted  pii
      ...
    last run: published 2026-11-01 14:45:30  298 published, 2 quarantined
    freshness: fresh
    use it in a contract's inputs:
      - name: customers
        contract: ordering/customers/contracts/customers.v1.odcs.yaml
        object: customers
    query: ATTACH 'warehouse/ordering.duckdb' AS ordering (READ_ONLY); SELECT * FROM ordering.customers.customers LIMIT 10;
  Reads: none
  Read by:
    marketing.campaign_audience v1.0.0 as customers
  Access: restricted columns first_name, last_name, email, phone, postal_code
    granted in clear to: marketing.campaign_audience
    Other domains read these columns as SHA-256 digests; ask ordering-team for a roles grant.
```

`find` and `show` rebuild the index in memory on every call, so they are never stale. A deprecated
version also shows `Superseded by` and `Still read by`.

## `python -m meshportal` and its exit codes

The `task` commands wrap `python -m meshportal`. Scripts should call it directly, or use `task -x`:
the `task` wrappers exit 0 on success and 201 (go-task's code for a failed command) on any failure, so
they hide which failure it was.

| Command                                               | 0                | 1                                                                 | 2                      |
| ----------------------------------------------------- | ---------------- | ----------------------------------------------------------------- | ---------------------- |
| `python -m meshportal search WORDS [--root DIR]`      | at least a match | no match (`no output contract matches '<WORDS>'`)                 | no words, or bad usage |
| `python -m meshportal show ID [--root DIR]`           | found            | unknown id (`meshkit: no output contract with id '<ID>'`)         | no id, or bad usage    |
| `python -m meshportal build [--root DIR] [--out DIR]` | built            | a contract cannot be loaded; the previous index and page are kept | bad usage              |

`--root` is the mesh root (the current folder by default) and `--out` the output folder (`<root>/discovery`
by default). `build` writes temporary files and renames them, so a failed build never leaves half an
index. If a domain's DuckDB file exists but cannot be opened, for example because a product is writing to
it, meshportal prints `meshkit: warning: cannot read warehouse/<domain>.duckdb: <reason>`, shows that
domain's run and freshness as `unknown`, and still gives everything the contracts say.

## The portal page

`task portal` opens `discovery/index.html`. It is one file with the index embedded in it, so you can open
it straight from disk, with no server, and send it to a colleague who cloned the repository.

- It opens in dark mode. The Dark | Light switch beside the title changes it, and the browser remembers
  the choice for the next visit.
- It shows one card per output contract version, grouped by domain, with the same facts as `task show`
  and a copy button on each snippet. The page says when it was built (`Built <timestamp>`), and freshness
  is as of that time.
- Search as you type. It lists the matches ranked best first, with the fields each one matched, in the
  same order as `task find` for the same words. The page ports SQLite's porter stemmer and FTS5's `bm25`
  to JavaScript, and a test compares it with SQLite.
- Filters for the domain, the status (active or deprecated), `Contains PII` (a column tagged `pii`) and
  `Incomplete documentation` (a missing `usage`, `limitations` or `tags`). Press `/` outside a text field
  to jump to the search box.
- The search is in the address as `#q=<words>`, so `discovery/index.html#q=email` runs that search. Each
  card has the anchor `#<id>@<version>`, for example `discovery/index.html#catalog.products@2.0.0`. A
  `Reads` or `Read by` entry goes to that product's card.
- A lineage graph of the products and what they read. Each product is a dot inside a coloured bubble for
  its domain, sized by its number of edges; a deprecated version is a hollow dot and the external
  supplier feed a grey diamond outside every bubble. The graph follows the search and the filters: it
  shrinks to the matching products and, faded, the products right next to them. Select a product to
  light up everything it reads from and everything that reads from it, and to open a panel with its
  owners, purpose, freshness, Reads and Read by. Select a bubble for the domain's panel: its README's
  first paragraph, its owners, products, and the domains it reads from and that read it. Drag a product
  or a whole bubble and the rest follows; Ctrl or Cmd with the wheel, or a pinch, zooms.
- The graph is drawn by Cytoscape.js 3.30.4 (MIT), vendored in `src/meshportal/portal/cytoscape.min.js`
  and inlined in the page, so the page needs no network at all. If the graph cannot be drawn, the page
  says so, and each card's `Reads` and `Read by` lists carry the same links.

## The index

`discovery/index.sqlite` is yours to open with any SQLite tool. It is rebuilt whole on every `build`, so
never edit it. Its tables, with their keys:

| Table      | One row per                                                                                | Key                                                    |
| ---------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------ |
| `products` | output contract file: id, name, status, domain, owners, purpose, usage, limitations, tags  | `contract_id`, `version`                               |
| `ports`    | output port (schema object): description, database, schema, table, quality rules           | `contract_id`, `version`, `port` (`<schema>.<object>`) |
| `columns`  | property of a port: logical type, classification, `pii`, tags, description                 | `contract_id`, `version`, `port`, `column`             |
| `lineage`  | `inputs` entry of a consumer: the upstream id, version and port, and the `access` it gets  | `consumer_id`, `consumer_version`, `input_name`        |
| `status`   | port: its last run, its last published run and its freshness verdict                       | `contract_id`, `version`, `port`                       |
| `runs`     | run in `ops.runs`, up to the last 10 per port                                              | `contract_id`, `version`, `port`, `run_id`             |
| `search`   | contract version: the FTS5 table (`porter unicode61`) over the words listed above          | `contract_id`, `version` (unindexed)                   |
| `domains`  | domain with an output contract: its `<domain>/README.md` and that README's first paragraph | `domain`                                               |

```sh
sqlite3 discovery/index.sqlite "SELECT contract_id, freshness FROM status"
```

### How freshness is judged

A port gets one verdict, from the latest published run in `ops.runs` for the same `contract_id`,
`contract_version` and port, and the `frequency` the contract promises in `slaProperties`
(`Contract.frequency`, the units of MK-33):

- `fresh`: the latest published run is no older than the promised frequency, as of the build time.
- `stale (last published <age> ago, promised every <value> <unit>)`: it is older.
- `no sla`: the contract has no `frequency`, or its unit is not one meshkit knows.
- `never published`: there is no published run for that version, for example before `task run`.
- `unknown`: the domain's file exists but cannot be read.

The verdict is a snapshot. A product that publishes after the build shows its old verdict until the next
`task discover`.

## Tests

```sh
task test
uv run pytest meshportal/tests -q
```

The suite needs the built mesh (`task up`) and Node.js v18 or newer on your `PATH`: the tests run the
page's JavaScript under Node. They check that its search returns the same list, in the same order, as
SQLite for a fixed set of searches and for every stemmed word in the mesh, and that the lineage graph
shows, lights up and places the products as the plan's examples say. Drawing the graph is checked in a
browser.
