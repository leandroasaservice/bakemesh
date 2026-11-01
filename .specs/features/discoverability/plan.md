# Discoverability

**Approved**: 2026-11-01 - user: "approved"

## Problem

A team that wants to build on the mesh cannot find a product by what it is for. What each product is
for is written only in the YAML comments at the top of its contract, which no tool reads. Who reads a
product is kept by hand in each domain README. Whether a product is fresh shows up only as a
`meshkit: warning:` line inside a consumer's run. Each domain's run log sits in its own DuckDB file,
so finding out whether a product published recently means opening that domain's file with a DuckDB
client and writing SQL. Someone who does not know the folder layout, SQL or DuckDB has no way in. The
evidence is in the repository:

- `docs/architecture.md`, Data product qualities, Discoverable: "There is no catalog or discovery
  service. Products are found through the product table on this page and the contract files. This is
  the weakest quality".
- `datacontract catalog` (datacontract-cli 1.2.7, already a dependency) builds an HTML page of the 12
  contracts. Its index shows `None` for every description and "No Team" for every contract. It prints
  `inputs` as raw JSON and shows no consumers and no run state. Its default output folder, `catalog/`,
  is the Catalog domain's folder: run with its defaults on 2026-11-01, it wrote untracked HTML files,
  including `catalog/.pre-commit-config.html`, into the Catalog domain.

When this ships, anyone with a checkout can:

- type `task portal` and browse every product on one page, searching as they type with the best match
  first: owner, purpose, address, columns, what each product reads and what reads it, its last run,
  and whether it is fresh
- type `task find -- <word>` and get the best-matching products first
- type `task show -- <id>` and get one product's card in the terminal
- open `discovery/index.sqlite` with any SQLite tool

Every output contract has to say what it is for, and every published column what it holds, or meshkit
refuses to run the product. Today 8 of the mesh's 83 published columns have a description, and only
because MK-23 requires one on PII columns.

## Shape

Discovery lives in `meshportal` (door 6), a second platform package beside `meshkit`. meshkit is the
data product experience plane: what each domain installs and runs. meshportal is the mesh experience
plane: what people use to find products across the mesh, and no product run needs it. meshportal
depends on meshkit like a domain does and reuses only its public API: `contract.load`,
`Contract.inputs()`, `Contract.grants_restricted`, and the declared refresh frequency, which meshkit
now exposes as `Contract.frequency` so that MK-33 and meshportal share one copy. It also reuses the
`ops.runs` log every run already writes. It adds no third-party Python dependency: the index is
written with the standard library's `sqlite3`, and FTS5 ships with it. The rules that change an
outcome run where the repo's tests reach them:

- in `meshkit` (`meshkit/tests`): the MK-37 purpose policy, the MK-38 column description policy and
  `Contract.frequency`
- in `meshportal` (`meshportal/tests`): which contracts are indexed, the search match and its ranking,
  the freshness verdict, and the data the portal embeds, including FTS5's own stemmed word index

The CLI and the page only present what `meshportal` returns. The page ranks in the browser with the
embedded index, a JavaScript port of the Porter stemmer and FTS5's BM25 formula, so it returns what
`task find` returns, in the same order. A test runs the page's JavaScript under Node and compares it
with SQLite (door 5).

1. A contract author writes ODCS `description.purpose` (with `usage`, `limitations` and contract-level
   `tags` when there is something to say) in each output contract, and a `description` on every
   property. `policies.enforce` (exists) refuses a product whose output contract has no non-blank
   `description.purpose` (MK-37) or a property with no non-blank `description` (MK-38), both door 2,
   before any data is read.
2. `meshportal` (door 6), run as `python -m meshportal build | search | show` and wrapped by
   `task discover`, `task find`, `task show` and `task portal`, finds every
   `<root>/<domain>/<product>/contracts/*.odcs.yaml`. It loads each one with `contract.load` (exists),
   keeps output contracts and drops ACL contracts.
3. `meshportal` (door 6) resolves each contract's `inputs` to the upstream contract's id, version
   and port. That gives one lineage edge per input, read in both directions. Each edge also records
   whether the upstream grants the consumer clear access, or is an ACL feed.
4. `meshportal` (door 6) opens each `warehouse/<domain>.duckdb` that exists, read-only. For each
   output port it reads its last 10 rows in `ops.runs` and the latest published row, keyed by
   `contract_id`, `contract_version` and `port`. It judges freshness against `Contract.frequency` (exists, made
   public: the contract's `slaProperties` `frequency` in MK-33 units).
5. `meshportal` (door 6) loads it all into a SQLite database with an FTS5 table (door 1): in memory
   for `search` and `show`, so they are never stale, and on disk for `build`.
6. out:
   - `build` writes `discovery/index.sqlite` (door 1) and `discovery/index.html` (door 4). The page
     embeds the index data and FTS5's stemmed terms per row and column, read from an `fts5vocab`
     table, with the BM25 statistics. `build` writes temporary files and renames them, so a failed
     build keeps the previous pair.
   - `search` prints ranked matches and `show` prints cards.
   - `task run`, and so `task up`, ends with `task discover`, and `task portal` builds, then opens the
     page in the default browser.

```mermaid
flowchart LR
    A[contract author] -->|1. description.purpose, tags| C[(contracts/*.odcs.yaml exists)]
    C -->|1. every run| P[policies.enforce exists, MK-37 door 2]
    T[task discover / find / show / portal new] -->|2. python -m| U[meshportal door 6]
    U -->|2. scan + contract.load exists| C
    U -->|3. inputs to lineage edges| U
    W[(ops.runs exists, per warehouse domain file)] -->|4. read-only| U
    U -->|5. load + FTS5| S[(SQLite door 1)]
    S -->|6. build| I[(discovery/index.sqlite door 1)]
    S -->|6. build| H[discovery/index.html door 4]
    S -->|6. search / show| O[stdout exists]
    H -->|6. task portal| B[browser exists]
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | new term: **discovery index**, the platform's generated, rebuildable registry of every output contract version, its ports, columns, lineage and run status. It lives in `discovery/`, beside `warehouse/` and `external/`, and belongs to no domain (AD-012) |
| domain | new term: **portal**, the one-page HTML view of the index |
| domain | the contract-level ODCS `description` and `tags` are new to the mesh. No meshkit code reads them today |
| stored data | 11 output contracts gain `description.purpose`, and `usage`, `limitations` and `tags` where they say something. The 75 published columns with no `description` gain one. The purpose sentence moves out of the header comment; the comment keeps what explains meshkit's mechanics. This is additive ODCS, so `task breaking` keeps passing. The ACL contract is unchanged |
| stored data | `discovery/` is new: generated, git-ignored (`/discovery/` in `.gitignore`), and deleted by `task clean`. `warehouse/` keeps one DuckDB file per domain and nothing else (AD-003) |
| readers | `policies.enforce`: every contract built by meshkit's own test fixtures (`catalog_doc`, `orders_doc` and the like in `meshkit/tests`) needs a purpose and a description on every output property, or the run is refused. Fixtures change in the commits that add MK-37 and MK-38. `demos/` edits contracts on the fly: a demo that adds a column must describe it |
| readers | `task run` now ends with `task discover`, so the demos' `task sample run` rebuild also refreshes `discovery/` |
| domain | AD-001 said meshkit is the only package built here. `meshportal` is a second platform package (AD-013), consumed by people, never by a product run |
| code | meshkit's freshness units move from `_UNITS` (private, `inputs.py`) behind a public `Contract.frequency` returning a `timedelta` or `None`. `inputs._warn_if_stale` (MK-33) reads it, with the same warnings as before |
| workspace | `meshportal/` joins `[tool.uv.workspace] members` in the root `pyproject.toml` and `uv.lock`. Its `meshportal/tests` is picked up by `task test`'s `*/tests` loop; `tests/test_mesh.py`'s suite check gains `meshportal/tests`. BH-17 (domains import only meshkit) is unchanged, because meshportal is not a domain |
| readers | `meshkit/tools/object_model.py --check` (in `task lint:docs`): `Contract.frequency` must appear in `meshkit/docs/developer/objects.md` |
| readers | docs: `docs/architecture.md` (Discoverable row, where data lives), `docs/governance.md` (MK-37 in the catalog and in "How the policies run"), `docs/contracts.md` (`description`, `tags`), `meshkit/docs/user/README.md` (the policy), `meshportal/README.md` (new: the commands, the portal, the index tables), `README.md` (commands, Node.js, the meshportal link), `docs/architecture.md` vocabulary (self-serve platform: two planes) |

```mermaid
erDiagram
    products ||--|{ ports : "publishes"
    ports ||--|{ columns : "declares"
    products ||--o{ lineage : "reads (consumer side)"
    ports ||--o{ lineage : "is read (upstream side)"
    ports ||--|| status : "last run, freshness"
    products ||--|{ search : "FTS5 rows"
    ops_runs ||--o{ status : "read only, per domain file"
```

New: the SQLite index (five tables and the FTS5 table `search`) and the portal page, both rebuilt in
full on every `build`. One-way constraints:

- the folder `discovery/`, the file names, and the table names, keyed by `contract_id` and `version`,
  then `port`, then `column` (door 1)
- the portal's card anchors (door 4)

Domain files are only ever read: `ops.runs` is never written.

## Surface

None - no route or API is added; nothing is consumed over a network. The commands below are consumed
by people and scripts with a checkout, and their output and exit codes are criteria in S2 to S5. The
exit codes below are those of `python -m meshportal`, the form scripts use. The `task` wrappers exit 0
on success and 201 (go-task's code for a failed command) on any failure; `task -x` passes the code
through:

- `task find -- TERM` (wraps `python -m meshportal search TERM [--root DIR]`): exit 0 at least
  one match, 1 no match, 2 no term or a usage error
- `task show -- ID` (wraps `python -m meshportal show ID [--root DIR]`): exit 0 found, 1
  unknown id, 2 no id or a usage error
- `task discover` (wraps `python -m meshportal build [--root DIR] [--out DIR]`, `--out` defaults
  to `<root>/discovery`): exit 0 built, 1 a contract cannot be loaded (nothing replaced), 2 usage error
- `task portal`: runs `task discover`, then opens `discovery/index.html` in the default browser; same
  exits as `build`
- the page `discovery/index.html`, opened from disk, no server; who: anyone with the checkout

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. the index other people open with SQLite tools | `discovery/index.sqlite`. Tables `products` (one row per output contract file, key `contract_id`, `version`; `tags` a JSON array), `ports` (+ `port` = `<schema>.<object>`), `columns` (+ `column`), `lineage` (one row per `inputs` entry: `consumer_id`, `consumer_version`, `input_name`, `upstream_id`, `upstream_version`, `upstream_port`, `access`), `status` (one row per port: last run and freshness), `runs` (up to the last 10 `ops.runs` rows per port). FTS5 table `search`, `tokenize='porter unicode61'` | DuckDB in `warehouse/discovery.duckdb`: full-text search needs the `fts` extension, which is not installed and downloads on first use, and it puts platform metadata among the domain files AD-003 reserves for domains. Self-registration (each product writes its own entry at publish): five writers, and a product that never ran is invisible |
| 2. contract rules every future output contract must meet | MK-37: non-blank ODCS `description.purpose` on every output contract. MK-38: non-blank `description` on every property of every output contract. Both: outcome refuse, guarantee `governance policy` | `customProperties: purpose`: ODCS has the field, the AD-011 reasoning. A warning instead of refusing: every other contract-shape policy refuses, and a warning in a run nobody reads leaves the product undiscoverable |
| 3. a mesh-wide decision | AD-012 in `.specs/STATE.md`: the index is pulled and rebuilt from the contracts and the domain files into SQLite in `discovery/`, not pushed by products and not stored in `warehouse/` | push self-registration and a DuckDB index, for the reasons in door 1 |
| 4. the portal's addresses, its search and its one external script | `discovery/index.html`, a single file with the index data embedded as JSON, with FTS5's stemmed terms and BM25 statistics; search ranks with a JavaScript Porter stemmer and FTS5's BM25 (`k1` 1.2, `b` 0.75, all columns weight 1); one card per output contract version with anchor `#<contract_id>@<version>` (e.g. `#catalog.products@2.0.0`). Mermaid pinned at `https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js` for the lineage graph only | `task catalog:html` with datacontract's catalog: no owner, no consumers, no run state, a second visual tool to explain, and its default output writes into `catalog/`. A local web app (Streamlit or similar): a running service and a new dependency. The DuckDB UI: SQL only, and its assets load from the internet. Drawing the graph in our own SVG: much more code for a teaching project. SQLite in the browser (sql.js): a WebAssembly download from a CDN, so search would stop working offline, and FTS5 is not confirmed in its standard build. A plain filter without ranking: the user asked for ranking in both |
| 5. a new prerequisite for the tests | Node.js (v18 or newer; v22.17.0 here) on `PATH` to run the portal search parity test; listed in the README's Prerequisites as needed only by `task test` | a browser walk only: it cannot compare every stemmed word or a fixed query set with SQLite on each run. No parity proof: the page and `task find` would drift silently |
| 6. a second platform package | `meshportal/` workspace member: `pyproject.toml` (`name = "meshportal"`, `requires-python = ">=3.12"`, dependencies `meshkit>=0.1,<0.2` and `duckdb` (already locked through meshkit), AGPL-3.0-only, hatchling, `src/meshportal`), `src/meshportal/` with `__main__.py`, `tests/`, `README.md`; meshkit's public API grows by `Contract.frequency` | discovery inside meshkit (`meshkit.discovery`): every domain would install HTML, a JavaScript stemmer and portal code it never runs, the Node.js test would sit in meshkit's suite, and discovery could reach into meshkit's private names |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Every product says what it is for (P1)

A product without a stated purpose does not run, and every product in the mesh states one.

**Acceptance Criteria**

1. IF an output contract has no non-blank `description.purpose` THEN `policies.enforce` SHALL refuse the product with `broke governance policy`, naming the contract file and `description.purpose` in the detail
   - no `description` → refused; `description: {usage: "…"}` only → refused; `purpose: "   "` →
     refused; `purpose: "One row per sale."` → accepted
2. WHEN a product breaks MK-37 and an earlier policy at once THEN the run SHALL report both in one `broke governance policy` message
3. WHERE a contract is an ACL contract (`type: local`, `format: csv`) the system SHALL NOT apply MK-37 or MK-38
   - `catalog/ingredients/contracts/supplier_feed.acl.odcs.yaml` with no `description` and undescribed
     properties → its product runs
4. IF a property of an output contract has no non-blank `description` THEN `policies.enforce` SHALL refuse the product with `broke governance policy`, naming the contract file and `<object>.<property>` for each one (MK-38)
   - `customer_id` with no `description` → refused, naming `customers.customer_id`; `description: ""`
     → refused; three undescribed properties → all three named in one message; every property
     described → accepted
5. The mesh SHALL give each of its 11 output contracts a non-blank `description.purpose` and each of its 83 published columns a non-blank `description`, and `task up` SHALL publish all ten products
6. WHEN `task breaking` compares the edited contracts with the commit before this feature THEN it SHALL exit 0
7. WHEN `task lint` runs on the edited contracts, code and docs THEN it SHALL exit 0
8. WHEN a contract declares `slaProperties` `frequency` THEN `Contract.frequency` SHALL return it as a `timedelta`, and `None` when there is none or its unit is not an MK-33 unit, and MK-33 SHALL warn exactly as before
    - `1 day` → 1 day; `2 h` → 2 hours; `unit: fortnight` → `None`; no `slaProperties` → `None`; an
      upstream last published 2 days ago with `1 day` → the same `is stale` warning as today
9. The workspace SHALL hold `meshportal` as a member that depends on `meshkit>=0.1,<0.2`, imports from meshkit only names without a leading underscore, and is imported by no domain and no meshkit module
    - `uv sync --all-packages` installs it; `python -m meshportal --help` exits 0; a `meshportal`
      import of `meshkit.inputs._UNITS` → the test fails

### S2: Find a product by a word (P1)

**Acceptance Criteria**

10. WHEN someone runs `task find -- TERM` THEN the system SHALL print one line `<id> v<version> (<status>) <name>` per matching output contract version, best match first by FTS5 `bm25`, then an indented `matched: <fields>` line, and exit 0
   - ties in rank are ordered by id, then version
11. WHEN a search runs THEN the system SHALL match TERM's words, case-insensitively and with porter stemming, against the contract's id, name, purpose, usage, limitations and contract tags, and against each port's name and description and each column's name, description and tags; every word must match
   - `customer` → `ordering.customers` listed first; `customers` → the same products as `customer`;
     `email` → `ordering.customers` and `marketing.campaign_audience`, each with `column email` in
     `matched`; `pii` → every contract with a column tagged `pii`; `unit_price_cents` →
     `catalog.products v2.0.0` and not v1.0.0 (v1 prices in dollars); `campaign franchise` → only
     contracts matching both words
12. IF TERM holds FTS5 syntax or punctuation THEN the system SHALL treat it as plain words and never fail with a query syntax error
   - `ordering.customers` → lists `ordering.customers`; `"` → no match, exit 1; `NOT` → searched as
     a word; `email*` → the same as `email`
13. IF a search matches nothing THEN the system SHALL print `no output contract matches '<TERM>'` on stderr and exit 1
14. IF `task find` is run with no term THEN the system SHALL print the usage on stderr and exit 2
15. The system SHALL leave ACL contracts out of the index
    - search `supplier` can list `catalog.ingredients` (its purpose says supplier), never
      `catalog.supplier-feed`
16. The system SHALL index deprecated contracts and print their status
    - search `menu` lists `catalog.products v1.0.0 (deprecated)` and `catalog.products v2.0.0 (active)`

### S3: A product card with lineage and run state (P1)

**Acceptance Criteria**

17. WHEN someone runs `task show -- ID` THEN the system SHALL print one card per contract version with that id, oldest version first
    - each card has the id, version, name, status, domain, owner (`team` members with role `owner`),
      purpose, usage, limitations and tags
    - and, for each port, its address `warehouse/<domain>.duckdb` `<schema>.<table>` and its columns
      (name, logical type, classification, `pii` when tagged)
    - `show catalog.products` → two cards, v1.0.0 (deprecated, schema `products`) then v2.0.0 (active,
      schema `products_v2`)
18. WHEN a card is shown THEN the system SHALL list under `Reads` each input as `<input name>: <upstream id> v<upstream version> <upstream port>`, with a suffix when the upstream has `restricted` columns
    - `(restricted columns hashed)` when the upstream is in another domain and does not grant this
      product
    - `(restricted columns in clear)` when it grants it, or is in the same domain
    - an input read through an ACL contract ends with `(external feed, ACL)`
    - `show marketing.campaign_audience` → `customers: ordering.customers v1.0.0 customers.customers
      (restricted columns in clear)`, `transactions: … (restricted columns hashed)`, and `franchises: …`
      with no suffix (no restricted columns)
    - `show marketing.franchise_campaign_summary` → `campaign_audience: … (restricted columns in clear)`
      (same domain)
    - `show catalog.ingredients` → `supplier_feed: catalog.supplier-feed v1.0.0 … (external feed, ACL)`
19. WHEN a card is shown THEN the system SHALL list under `Read by` every output contract whose `inputs` points at this version, as `<consumer id> v<consumer version> as <input name>`, derived from the contracts, not from a README
    - `show catalog.products` → `Read by` of v1.0.0 lists `recommendations.product_affinity` and
      `recommendations.next_cookie`; v2.0.0 lists `marketing.campaign_audience v1.0.0 as products`,
      `procurement.supply_risk v1.0.0 as products` and `procurement.supply_risk v1.0.0 as recipe_lines`;
      `show procurement.supply_risk` → `Read by: none`
20. WHEN a card is shown THEN the system SHALL give, per port, the latest run in `ops.runs` for that `contract_id`, `contract_version` and port (`status`, `finished_at`, `published_rows`, `quarantined_rows`) and the `finished_at` of the latest published run
    - after `task up`, `ordering.customers` → last run `published`, 298 published, 2 quarantined
21. WHEN a card is shown THEN the system SHALL give each port one freshness verdict: `fresh`, `stale (last published <age> ago, promised every <value> <unit>)`, `no sla` or `never published`
    - `fresh`: the latest published run is no older than the `frequency` in `slaProperties`
    - `stale`: it is older
    - `no sla`: there is no `frequency`, or its unit is not an MK-33 unit
    - `never published`: there is no published run for that version
    - examples: published 1 hour ago with `1 day` → `fresh`; published 2 days ago with `1 day` → `stale`;
      `unit: fortnight` → `no sla`; domain file absent → `never published`
22. IF a domain file exists but cannot be opened THEN the system SHALL print `meshkit: warning: cannot read warehouse/<domain>.duckdb: <reason>` on stderr, show run and freshness as `unknown` for that domain's ports, still give everything from the contracts, and exit as if the file were readable
    - a product holding the file open for writing → `unknown`, exit 0
23. IF no output contract has id ID THEN `show` SHALL print `meshkit: no output contract with id '<ID>'` on stderr and exit 1
24. WHEN `find`, `show` or `build` runs THEN the system SHALL leave each `warehouse/<domain>.duckdb` byte-identical

25. WHEN a card is shown THEN the system SHALL give, for each port, a copyable `inputs` entry (`name`, `contract`, `object`) and a copyable query `ATTACH 'warehouse/<domain>.duckdb' (READ_ONLY); SELECT * FROM <schema>.<table> LIMIT 10;`
    - `show ordering.customers` → `- name: customers`, `contract:` `ordering/customers/contracts/customers.v1.odcs.yaml`,
      `object: customers`, and `ATTACH 'warehouse/ordering.duckdb' (READ_ONLY); SELECT * FROM customers.customers LIMIT 10;`
26. WHERE a contract has `restricted` columns the card SHALL list them, the products granted clear access under `roles`, and `Other domains read these columns as SHA-256 digests; ask <owner> for a roles grant.`
    - `show ordering.customers` → five restricted columns, granted `marketing.campaign_audience`, owner
      `ordering-team`; `show ordering.franchises` → no access section
27. WHERE a contract is `deprecated` and declares `superseded_by` the card SHALL link to the superseding version and list `Still read by` with the consumers of the deprecated version
    - `show catalog.products` v1.0.0 → `Superseded by catalog.products v2.0.0`, `Still read by:
      recommendations.product_affinity, recommendations.next_cookie`; v2.0.0 → no such section
28. WHEN a card is shown THEN the system SHALL give, per port, up to its last 10 runs (status, `finished_at`, published and quarantined rows), the contract's `quarantine_threshold_pct`, and the number of quality rules the port declares
    - `show procurement.supply_risk` → quality rules counted per port, 4 in all; a port never run →
      `no runs yet`
29. WHEN a card is shown THEN the system SHALL give a documentation line for the optional fields, `usage ✓|✗  limitations ✓|✗  tags ✓|✗`, and the paths of the product's `README.md` and contract file
    - a contract with `usage` and `tags` but no `limitations` → `usage ✓  limitations ✗  tags ✓`

### S4: The index on disk (P2)

**Acceptance Criteria**

30. WHEN someone runs `task discover` THEN the system SHALL write `discovery/index.sqlite` with the tables `products`, `ports`, `columns`, `lineage`, `status` and the FTS5 table `search`, and `discovery/index.html`, print `discovery: <n> contracts, <p> ports, <c> columns, <e> lineage edges -> discovery/` and exit 0
    - after `task up`: 11 contracts and 18 lineage edges, one per `inputs` entry in the mesh
31. WHEN `build` runs again THEN the system SHALL replace the whole index and page, with no duplicate rows
32. IF a contract cannot be loaded (invalid YAML or invalid ODCS) THEN `build` SHALL print `meshkit: cannot load <contract path>: <reason>` on stderr, exit 1, and leave the previous `index.sqlite` and `index.html` unchanged
33. WHEN `task run` or `task up` runs THEN the system SHALL end with `task discover`, so `discovery/index.sqlite` and `discovery/index.html` exist afterwards
34. WHEN `task clean` runs THEN the system SHALL delete `discovery/` with `warehouse/` and `external/`
35. The system SHALL write nothing to `warehouse/` and SHALL keep `discovery/` out of git (`/discovery/` in `.gitignore`)

### S5: The portal (P2)

The page anyone can open: the same facts as `show`, for every product, searchable as you type.

**Acceptance Criteria**

36. WHEN someone runs `task portal` THEN the system SHALL rebuild the index and open `discovery/index.html` in the default browser
37. WHEN the page opens THEN it SHALL show one card per output contract version, grouped by domain, with the facts of criteria 17 to 21, each card at anchor `#<contract_id>@<version>`
    - opening `discovery/index.html#catalog.products@2.0.0` lands on the products v2.0.0 card
38. WHEN someone types in the page's search box THEN the page SHALL list the matching products ranked best first, each with the fields it matched, using the same matching as criterion 11 and the same order as `task find` for the same words
    - `customer` → the Customers card first; `customers` → the same list as `customer`; `email` → the
      `ordering.customers` and `marketing.campaign_audience` cards; `ordering.customers` → no error,
      lists Customers
    - for each of a fixed set of searches, the page's list equals `task find`'s list, in the same order
    - an empty box → all 11 cards, grouped by domain
39. WHEN someone picks a domain or a status (active, deprecated) in the page's filters THEN the page SHALL keep only the cards that match the filters, in rank order while a search is typed
40. WHEN someone turns on the page's `Contains PII` filter THEN the page SHALL keep only products with a column tagged `pii`
    - → `ordering.customers`, `ordering.transactions`, `marketing.campaign_audience`
41. WHEN someone turns on the page's `Incomplete documentation` filter THEN the page SHALL keep only products missing `usage`, `limitations` or `tags`
42. WHEN someone types a search THEN the page SHALL put it in the address as `#q=<words>`, and WHEN the page opens with `#q=<words>` THEN it SHALL run that search
    - opening `discovery/index.html#q=email` → the ranked `email` results; `#catalog.products@2.0.0`
      still lands on that card
43. WHEN someone presses `/` outside a text field THEN the page SHALL put the cursor in the search box
44. WHEN a card is shown in the page THEN it SHALL hold the facts of the card criteria in S3 (25 to 29) too, with a copy control on each snippet, and its README and contract paths as links relative to the page
45. IF no card matches the search and filters THEN the page SHALL show `No product matches.` with a control that clears the search and filters
46. WHEN someone uses a `Reads` or `Read by` entry on a card THEN the page SHALL go to that product's card at its anchor
47. WHEN the page opens THEN it SHALL show the build time and the number of products, and label freshness as of the build time
    - a product fresh at build time shows `fresh at build`, and the page says `Built <timestamp>`
48. WHEN the page opens with internet access THEN it SHALL draw the mesh's lineage graph: one node per output contract version, one edge per lineage edge
49. IF the Mermaid script cannot load THEN the page SHALL replace the graph with `The lineage graph needs internet access; each card's Reads and Read by list the same links.` and work otherwise
50. WHILE the browser window is 390 px wide or wider the page SHALL show every card and control with no horizontal page scroll, and it SHALL follow the system's light or dark mode
51. WHILE the list scrolls the page SHALL keep the search box and filters in view
52. The page SHALL work opened straight from disk as a local file, with no server, and SHALL load no script other than the pinned Mermaid URL

### S6: The docs and the decision (P3)

**Acceptance Criteria**

53. The architecture doc SHALL describe the index, the portal and the four `task` commands in its Discoverable row, without the sentence "There is no catalog or discovery service", and list `discovery/` under "Where data lives" beside `external/` as the platform's folder, owned by no domain
54. The governance doc SHALL list MK-37 and MK-38 in its catalog table (area Discoverability, applies to output contracts, outcome refuse, guarantee `governance policy`), in "How the policies run", and in an entry each with the rule, why, where it is enforced and tested, and its limits
55. The architecture doc SHALL name both platform packages in its vocabulary, meshkit as the data product experience plane and meshportal as the mesh experience plane, and `meshportal/README.md` SHALL describe the four `task` commands, the portal and the index tables
56. The README SHALL list Node.js in its Prerequisites as needed only by `task test`, for the portal search parity test; the contracts doc SHALL describe the contract-level `description` (`purpose` required, `usage`, `limitations`) and `tags`; the meshkit user guide SHALL describe MK-37 and MK-38; the contracts doc SHALL say every output property needs a `description`; the README SHALL list `task discover`, `task find`, `task show` and `task portal`
57. The decision log SHALL hold AD-013 in `.specs/STATE.md`: `meshportal` is a second platform package for the mesh experience plane, superseding AD-001 in part, with the reason (domains do not install discovery) and the trade-off (two packages to version)
58. The decision log SHALL hold AD-012 in `.specs/STATE.md`: a pull-built SQLite index and portal in `discovery/`, with the reasons (AD-003 keeps `warehouse/` for domains, metadata apart from data, FTS5 with no download) and the trade-offs (stale until rebuilt, a second engine, the graph needs internet)

## Out of scope

| Excluded | Why |
| --- | --- |
| Products registering themselves at publish (push) | rejected in AD-012: five writers, and a product that never ran is invisible |
| A running catalog service, web app or the DuckDB UI | the project runs on a laptop with no service; the portal is a file. Rejected in door 4 |
| `task catalog:html` (datacontract's HTML catalog) | replaced by the portal, which shows owners, consumers and run state. `datacontract catalog` stays usable by hand, with `--output` pointed outside the domains |
| Removing the HTML files `datacontract catalog` wrote into `catalog/` | untracked files the user created; left for the user to delete |
| Replacing the hand-kept consumer tables in the domain READMEs | they carry prose the index does not. `show` and the portal are the derived source; reconciling the two is a later change |
| Converting `team` to the ODCS 3.1 object form | it changes MK-21's input on every contract; discovery reads the owner from either form |
| Usage telemetry (who actually queries a product) | meshkit records no reads. Lineage covers declared consumers only |
| A lineage graph that works offline | needs a renderer of our own; the cards' links carry the same edges offline (criterion 49) |
| Sample rows in the portal | every embedded value is readable by anyone who opens the file; a safe version needs per-column masking rules, a separate feature |
| Column-level lineage | meshkit matches upstream columns by name only, so renamed columns would show wrong lineage |
| Ranking by popularity (consumer count) | it would break the parity between the page and `task find` |
| ACL contracts in the index or under MK-37 and MK-38 | an ACL contract is consumer-owned and never published, so no other domain can discover or read it |
| `--json` output for `find` and `show` | the SQLite file serves machine readers |
| Updating `.specs/features/meshkit/spec.md` with MK-37 | as with AD-011, the old feature specs stay as planned and verified. MK-37 lives in this plan and in governance.md |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Uncommitted user edits before planning | committed as-is in two commits (`92ef2a1`, `16f639e`) | user chose "Commit them first" | y |
| Uncommitted user edits before building (MK-35 placement, MK-36 input names) | committed by concern in `55137a2`, `7bf79d4`, `212637e`; this feature's policies take MK-37 and MK-38 | user: "you can commit the edits by concern" | y |
| Node.js for the tests | a prerequisite (door 5) | user: "Node,js is a prerequisite" | y |
| Column descriptions | a refusing policy, MK-38 | user: "Column descriptions should be a policy" | y |
| Extra card and page features | how-to-use snippets, access section, migration status, trust panel with the last 10 runs, documentation line, README and contract links, `Contains PII` and `Incomplete documentation` filters, `#q=` search address, `/` shortcut, `task run` ends with `task discover` | user: "OK." to items 1 to 8 | y |
| How find/show read the index | rebuilt in memory on every call; `build` also writes it to disk, run by `task discover`, `task portal` and at the end of `task up` | user chose "Both" | y |
| Commands people type | `task find -- TERM`, `task show -- ID`, `task portal`, `task discover`; `python -m meshportal` stays for scripts and tests | user: "Long commands in cli will make discovery difficult"; proposal accepted with "Yes, update" | y |
| Visual tool | a static portal page built with the index, replacing `task catalog:html` | user: "a lack of a more visual-friendly discovery tool would be bad"; proposal accepted with "Yes, update" | y |
| Index engine | SQLite with FTS5 (`porter unicode61`), domain files stay on DuckDB | user chose SQLite; "Yes, update" | y |
| Index location | `discovery/` at the mesh root, outside `warehouse/` | user: "don't you think discovery should be outside warehouse?"; "Yes, update" | y |
| Ranking in the portal | the page ranks the same way as `task find`, best match first | user: "i would like rank in both features" | y |
| How the page stems a typed word | a JavaScript port of the Porter algorithm, proven equal to SQLite's `porter` tokenizer on every word in the mesh | the alternative, sql.js, breaks offline search | n |
| Where discovery code lives | a separate workspace package, `meshportal`; MK-37 stays in meshkit | user: "Let's make meshportal separate" | y |
| MK-37 outcome | refuse, like every other contract-shape policy | proposed as "a policy refusing contracts without description.purpose" and the user asked to handle everything as proposed | y |
| Required fields | only `description.purpose`; `usage`, `limitations` and `tags` optional | purpose is what a searcher needs first; requiring the rest invites filler | n |
| Contract tag vocabulary | each contract tags its kind (`source-aligned` or `aggregate`) plus a few subject words (`menu`, `sales`, `campaign`, …), lower case; not enforced | gives search something to land on without a new policy | n |
| What happens to header comments | the "what it is" sentence moves to `purpose`; the rest (why meshkit does X) stays as a comment | comments still explain mechanics to contract authors | n |
| Search exit code with no match | 1, like `grep` | scripts can branch on it | n |
| Status shown for a never-run domain | `never published`, not an error | a fresh checkout before `task run` must still be searchable | n |
| Freshness keyed by version | latest published run for the same `contract_id` and `contract_version` | v1 and v2 of `catalog.products` run separately; MK-33 keys by id only and is left as it is | n |
| Portal widths and theme | works from 390 px (a phone) to desktop; follows the system's light or dark mode; no theme toggle | no capture settles it; a teaching page is opened on laptops and shared to phones | n |
| How `task portal` opens the page | `python -m webbrowser` on the file's `file://` URL | works on macOS, Linux and Windows with no new tool | n |
| Exit codes of the `task` wrappers | 0, 1 and 2 are promised by `python -m meshportal search\|show\|build`; `task find`, `show`, `discover` and `portal` exit 0 on success and non-zero (201) on any failure, and the READMEs point scripts at `python -m meshportal` or `task -x` | go-task 3.54.0 exits 201 on any failed command (found in the checks phase); user (2026-11-01): "On python -m (Recommended)" | y |
| The ACL edge in the lineage graph | 11 contract-version nodes plus 1 node styled as an external feed for `catalog.supplier-feed`; all 18 edges drawn | user (checks phase, 2026-11-01): "External feed node (Recommended)" | y |
| The card's copyable query | `ATTACH 'warehouse/<domain>.duckdb' AS <domain> (READ_ONLY); SELECT * FROM <domain>.<schema>.<table> LIMIT 10;` (criterion 25's two-part name fails in DuckDB: the default catalog stays `memory`) | user (build, 2026-11-01): "Alias + 3-part name (Recommended)" | y |
| `Read by` order | by consumer id, then version, then input name; criterion 27's example reads `recommendations.next_cookie, recommendations.product_affinity` | user (build, 2026-11-01): "Alphabetical (Recommended)" | y |
| Commit subject convention | subjects end with a period, as in the repo history and the `commit-author` rule; `check_commit.py` is run with the period stripped, because it refuses a trailing period | the repo convention wins over the skill's generic rule | n |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - no capture or binding source; the product matches the request.

## Sources

- conversation 2026-11-01 - binding - the agreed scope: MK-37 purpose policy, `meshportal` as a separate package, short `task` commands, a visual portal, a SQLite index with FTS5 in `discovery/` outside `warehouse/`, AD-012
- `docs/architecture.md` Data product qualities - the "weakest quality" evidence
- `datacontract catalog` run on the 12 contracts (datacontract-cli 1.2.7) - what the stock HTML catalog shows and lacks
- Zhamak Dehghani, *Data Mesh*, discoverable quality - non-binding - the concept being taught
