# bakemesh

Bakehouse is a cookie franchise, rebuilt as a small data mesh on a laptop: five domains (Catalog,
Ordering, Recommendations, Marketing, Procurement) publish ten data products to each other through ODCS data
contracts, one domain guards itself from an external supplier feed with an anti-corruption layer, and
all of them run on one platform library, `meshkit`, which enforces the contracts on DuckDB. The data is
synthetic, and the mesh can be broken on purpose to watch each guarantee fail safely.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 or newer and the workspace)
- [Task](https://taskfile.dev/)
- [Node.js](https://nodejs.org/) v18 or newer, needed only by `task test`, for the portal search parity test

## Commands

Run everything from the repository root.

```sh
task up         # install the workspace, generate the sample data, publish all ten products
task test       # build the mesh, then run every test suite
task demos      # run the five failure demos in sequence; each one rebuilds the mesh when it ends
task lint       # ruff (Python), sqlfluff (transform SQL), mdformat and pymarkdown (docs), datacontract lint (contracts)
task lint:fix   # apply what ruff, sqlfluff and mdformat can fix on their own (mdformat aligns the Markdown tables)
task breaking   # fail on a breaking contract change that keeps its major version (REF=<git ref>, default main)
task discover   # build the discovery index (discovery/index.sqlite) and the portal page (discovery/index.html)
task find -- customer   # list the products that match the words, best match first
task show -- ordering.customers   # print a product's card: owner, columns, lineage, last run
task portal     # rebuild the index, then open the portal page in your browser
task clean      # delete the generated warehouse/, external/ and discovery/ directories
```

`task --list` shows the rest, including one `task lint:<python|sql|docs|contracts>` per linter and one
`task demo:<name>` per demo. The rules live in `pyproject.toml` (`[tool.ruff]`), `.sqlfluff`,
`.mdformat.toml` and `.pymarkdown.json`; `uv run pre-commit install` runs the same checks before every commit.

## Docs

- [Architecture](docs/architecture.md): domains, products, how data flows between them, where it lives.
- [Contracts](docs/contracts.md): the conventions meshkit enforces and the guarantee each contract field triggers.
- [Governance](docs/governance.md): the catalog of policies meshkit enforces on every product, why each exists and what it does not cover.
- [Demos](docs/demos.md): what each failure demo breaks and what to look for in its output.
- [meshkit](meshkit/README.md): the platform library, with its user guide and maintainer docs.
- [meshportal](meshportal/README.md): the discovery tool, with the index tables and the portal page.

## Domains and data products

| Domain                                       | Data products                                                                                                                            |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| [catalog](catalog/README.md)                 | [ingredients](catalog/ingredients/README.md), [products](catalog/products/README.md)                                                     |
| [ordering](ordering/README.md)               | [franchises](ordering/franchises/README.md), [customers](ordering/customers/README.md), [transactions](ordering/transactions/README.md)  |
| [recommendations](recommendations/README.md) | [product_affinity](recommendations/product_affinity/README.md), [next_cookie](recommendations/next_cookie/README.md)                     |
| [marketing](marketing/README.md)             | [campaign_audience](marketing/campaign_audience/README.md), [franchise_campaign_summary](marketing/franchise_campaign_summary/README.md) |
| [procurement](procurement/README.md)         | [supply_risk](procurement/supply_risk/README.md)                                                                                         |

## License

AGPL-3.0, see [LICENSE](LICENSE).
