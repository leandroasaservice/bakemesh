# Lineage graph

**Approved**: 2026-11-01 - user: "It's OK for now. I want to start the implementation in a fresh session"

## Problem

The portal's lineage graph is a picture, not a tool. Someone looking at `discovery/index.html` sees 12
boxes and 18 arrows drawn once by Mermaid, and nothing more:

- It does not say which domain a product belongs to. `catalog.products v2.0.0` and
  `procurement.supply_risk v1.0.0` sit side by side as boxes of the same colour; the domain is only in
  the id's prefix, so seeing which domains feed which takes reading every label.
- It does not answer anything. A box cannot be clicked: to learn who owns a product, what it is for or
  whether it is fresh, the reader leaves the graph, scrolls the card list and finds the card by eye.
- It does not follow the search. Typing `email` or choosing a domain narrows the cards to the matches,
  but the graph keeps drawing all 12 nodes, so it cannot show how the matches connect.
- Tracing a product's lineage, everything it depends on and everything that depends on it, means
  following arrows by hand across the whole drawing.

Evidence: the user, 2026-11-01: "we show the relation between products given their contract, but we
dont display to wich domain they belong to. I'd like those products belonging to a domain to be
represented inside a bubble (the domain)", and "I'd like to make the lineage graph interactive. Users
can interact with the lineage graph and gather the information about a product, or when I filter
things using the graph shrinks to my search space only". The graph source today
(`meshportal/src/meshportal/page.py`, `graph`) is a flat `flowchart LR` with no grouping or style.

When this ships, someone opening the portal sees each product inside a coloured bubble for its domain,
with deprecated versions and the external feed drawn apart. They select a product to see who owns it,
what it is for and whether it is fresh, with its whole upstream and downstream chain lit up, and they
step along its Reads and Read by without leaving the graph. As they search or filter, the graph
re-draws itself around the matches and the products directly next to them.

## Shape

This reuses the cards the page already embeds, the page's own search and filters (`PortalSearch.rank`,
`PortalFilters.apply`) and the lineage the index already holds; it adds no Python dependency and
changes neither the index nor the search. The rules that change what the graph shows run in pure
functions the repo's tests reach: which nodes, edges and domain bubbles the graph data holds
(`meshportal.page`, `meshportal/tests`), and which of them a set of results shows and which a
selection lights up (`graph.js`, run under Node in `meshportal/tests` like `search.js`); `ui.js` only
draws what those functions return.

0. `task discover` -> `meshportal.index` (exists) - also reads the first paragraph of each domain's
   `<domain>/README.md` and writes it to the index's new `domains` table (door 2)
1. `meshportal.page` (exists) - embeds the `domains` rows as `data.domains`; `graph(cards)` returns the graph as data instead of
   Mermaid source: one domain bubble per domain, one node per output contract version, one
   external-feed node per ACL upstream, one edge per lineage edge, embedded in the page as `data.graph`
2. the page opens -> `ui.js` (exists) - hands `data.graph` to Cytoscape.js (door 1), inlined in the page
   like the page's own scripts, which draws the products at the positions `graph.js` (new) computes; `ui.js`
   paints each domain's bubble, the field outline `graph.js` returns, on a canvas under the graph
3. the reader types or filters -> `ui.js` (exists) - takes the keys `PortalFilters.apply` keeps and asks
   `graph.js` (new) which nodes, edges and bubbles to show: the matches, their direct neighbours as
   context, the edges that touch a match; Cytoscape re-lays out the graph to them
4. the reader selects a node -> `graph.js` (new) - returns the node's full upstream and downstream chain;
   `ui.js` (exists) lights it up and fills the detail panel from the node's card; for a selected domain
   bubble, `graph.js` returns its products, the edges in and out of it and the domains on either side, and
   the panel adds the domain's row from `data.domains`
5. out: the graph, the detail panel and the cards in the page; nothing persists

```mermaid
flowchart LR
    I["meshportal.index (exists)"] -->|0. domains table| P["meshportal.page (exists)"]
    P -->|1. data.graph, data.domains| U["ui.js (exists)"]
    U -->|2. elements| C["Cytoscape.js (door 1)"]
    U -->|3. kept keys| G["graph.js (new)"]
    G -->|3. shown nodes and edges| U
    U -->|4. selected key| G
    G -->|4. chain| U
    U -->|5. out: panel, highlight| U
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | nothing: domain, lineage edge and external feed keep their meaning |
| stored data | the index (`discovery/index.sqlite`) gains the `domains` table (door 2); the index and the page are rebuilt whole by every `task discover`, so there is nothing to migrate. The `task discover` summary line is unchanged |
| readers | the cards' markup changes look, not facts (criterion 32); `data.graph` in the page's embedded JSON changes from a Mermaid string to an object; its only reader is `ui.js` (criteria 1-3). C59 and C62 of discoverability prove the Mermaid source and the Mermaid URL: their tests change with this feature (criteria 1, 20). The meshportal README and AD-012 name Mermaid and say the graph needs internet access (criterion 22) |

```mermaid
erDiagram
    domains ||--o{ products : "holds"
```

New: the `domains` table and its relation to `products` (by the `domain` name). One-way constraints: `domain`
the primary key (door 2).

## Surface

None - nothing consumed outside. `data.graph` is read only by the page's own script.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. the graph renderer, vendored and inlined | Cytoscape.js 3.30.4 (MIT), `cytoscape.min.js` copied byte for byte from `https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.30.4/cytoscape.min.js` (373,734 bytes) into `meshportal/src/meshportal/portal/cytoscape.min.js` with its licence header kept, and inlined into `index.html` as `<script id="portal-cytoscape">` like the page's own scripts; its `preset` layout, with the positions computed by `graph.js`'s forces (criteria 27-30), no layout or physics extension, and no compound parent nodes: the bubbles are field outlines the page paints itself (criterion 38), because Cytoscape 3.30 draws a parent only as a box. The page loads nothing from the network: the Mermaid `<script src>` is removed | Keep Mermaid (user, 2026-11-01, chose another option): a fixed picture, no selection, no re-layout, and loaded from a CDN. Cytoscape.js from the CDN: the portal runs local only (user, 2026-11-01: "The portal is meant to run local only."). Our own SVG layout: hundreds of lines of layout code to own; discoverability turned it down as "much more code for a teaching project". Cytoscape's built-in `cose` layout: tried in the sample on 2026-11-01, its domain bubbles overlapped and `procurement.supply_risk` landed inside the `ordering` bubble; it is also random, so no test can pin a picture. A layout extension (`fcose`, `dagre`, `elk`): two to three more libraries to vendor, and `elk` alone is over 1 MB |

| 2. the `domains` table in the index other people query | `CREATE TABLE domains (domain TEXT NOT NULL PRIMARY KEY, readme TEXT, description TEXT)`: one row per domain that holds an output contract; `readme` the path from the mesh root (`catalog/README.md`) or NULL; `description` the README's first paragraph after its title, its lines joined with single spaces and Markdown left as written, or NULL | A `<domain>/domain.yaml` with a description (user, 2026-11-01, chose the README): one more file per domain to keep in step with the README. Embedding the paragraph in the page only: the index is the record the page is built from, and `sqlite3` users would not see it |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Products drawn inside their domain (P1)

The graph shows the mesh by domain: one coloured bubble per domain with its products inside.

**Acceptance Criteria**

1. WHEN someone runs `task discover` THEN `data.graph` in `discovery/index.html` SHALL hold one domain
   bubble per domain of an output contract, one node per output contract version, one external-feed node
   per ACL upstream and one edge per lineage edge, each edge with its source, target and input name
   - after `task up`: 5 bubbles (`catalog`, `marketing`, `ordering`, `procurement`, `recommendations`),
     11 product nodes, 1 external-feed node (`catalog.supplier-feed v1.0.0`), 18 edges
   - `catalog.products v2.0.0` -> `procurement.supply_risk v1.0.0` is 2 edges, `products` and
     `recipe_lines`: one per input, never merged
2. The graph SHALL draw each product node inside its domain's bubble, and the external-feed node in no bubble
   - `catalog.products v1.0.0` and `catalog.products v2.0.0` in `catalog`; `catalog.supplier-feed v1.0.0`
     in none, though its id starts with `catalog.`
3. The graph SHALL label each product node with its id without the domain prefix, and its version, and give
   it its status and its card key (`<id>@<version>`); an external-feed node keeps its full id and has no card key
   - `catalog.products v2.0.0` reads `products v2.0.0` inside the `catalog` bubble;
     `catalog.supplier-feed v1.0.0` reads `catalog.supplier-feed v1.0.0`
4. WHEN the page draws the graph THEN each domain SHALL have its own bakery colour, a hue for borders and
   edges and a tint for its bubble, given to the domains in name order:

   | Slot | Domain today | Colour | Light hue / tint | Dark hue / tint |
   | --- | --- | --- | --- | --- |
   | 1 | `catalog` | wheat crust | `#B7791F` / `#F7E7C6` | `#E3B15A` / `#3A2D14` |
   | 2 | `marketing` | raspberry jam | `#B4405E` / `#F6DDE3` | `#E7839C` / `#3B1D25` |
   | 3 | `ordering` | pistachio | `#5F7F2E` / `#E4EDD3` | `#A9C77A` / `#26301A` |
   | 4 | `procurement` | mint icing | `#2F8273` / `#D6EDE8` | `#7FCDBE` / `#173029` |
   | 5 | `recommendations` | blueberry | `#4A5A9A` / `#DEE2F2` | `#9DA9E0` / `#1F2440` |

   - in both schemes the label text on each tint is at least 4.5:1 and each hue against the page surface
     at least 3:1 (WCAG contrast); the five values above give 10.7:1 and 3.6:1 at their lowest
   - a sixth domain takes slot 1 again
5. The graph SHALL draw each product as a dot in its domain's hue, sized by its number of edges (16 px plus
   6 px times the square root of the count), a deprecated version as a hollow dot with a dashed rim, and an
   external feed as a grey diamond; it SHALL carry a legend naming each domain's colour, `deprecated`,
   `external feed`, `context` and what a dot's size means
   - `marketing.campaign_audience` (6 edges) is the biggest dot, 31 px; `ordering.customers` (1 edge), 22 px
6. WHEN the page opens with an empty search THEN it SHALL draw every bubble, node and
   edge of criterion 1, with no edge label; an edge shows its input name only while it is lit (criterion 13)

27. The graph SHALL start each node at its row place and let forces move it from there, as Obsidian's graph
    does: edges pull their ends together, nodes push each other apart, a domain's products pull toward their
    centre, and a light pull keeps upstream above downstream. Row places: a node's depth is the longest path
    to it from a node that reads nothing; a domain bubble, and an external feed, sits in the row of the floor
    of its nodes' mean depth; groups in a row sit side by side in name order; products in a bubble go by
    depth, then label; a row left empty by the search or filters closes up
    - after `task up`, empty search: row 1 `catalog.supplier-feed` and `ordering`; row 2 `catalog` and
      `recommendations`; row 3 `marketing` and `procurement`
    - the strong case: `marketing` holds depths 3 and 4, mean 3.5, so it shares row 3 with `procurement`
      (depth 3) and does not get a row of its own
    - Domain `procurement`: `ordering` (context), then `catalog` (context), then `procurement`: 3 rows
30. WHEN the forces settle THEN no point SHALL lie inside two domains' bubbles, no two dots of one domain SHALL sit
    closer than 70 units, and the nodes of depth 0 SHALL sit higher on average than the nodes of depth 3 and more
    - after `task up`, from the row places with no jitter: 0 points inside two bubbles on a 7-unit grid; every
      dot at least 70 units from the other dots of its domain and at most 150 from the nearest of them, so each
      domain is one bubble (criterion 38)
38. The graph SHALL draw each domain's bubble as a field outline: each of the domain's shown dots adds
    `(1 - d²/R²)²` within `R = 120 + its radius`, each other shown dot takes away 1.4 times the same with
    `R = 70 + its radius`, and the bubble is where the sum passes 0.75; it SHALL fill with the domain's tint, edge
    in its hue, carry the domain's name above it, and follow its dots as they move
    - every shown dot of a domain lies inside its own bubble, and no dot lies inside another domain's
    - the strong case: two dots of one domain 150 units apart make one bubble; pulled 300 apart, two

28. WHEN the reader drags a product or the external feed THEN it SHALL follow the pointer and the forces pull
    its neighbours after it; WHEN the reader drags a domain bubble THEN its products SHALL move with it as one
    and the other domains give way; on release the forces take over again, nothing stays pinned; a press with no
    movement SHALL still select (criterion 13)
29. WHEN the search or filters change THEN a node that stays shown SHALL keep its place and a newly shown node
    SHALL start at its row place; WHEN the reader uses `Reset layout` THEN every shown node SHALL go back to its
    row place and the forces settle again
31. WHILE nothing is selected, WHEN the pointer rests on a node THEN the graph SHALL bring out the node, its
    direct neighbours and the edges between them in the domain colours and fade the rest; moving off SHALL
    bring the rest back
    - pointer on `catalog.ingredients v1.0.0`: it, `catalog.supplier-feed`, `catalog.products v2.0.0`,
      `procurement.supply_risk` and 3 edges

### S2: The graph follows the search and the filters (P1)

The graph shrinks to the search space: the matches, and what sits right next to them.

**Acceptance Criteria**

7. WHEN the search or a filter changes THEN the graph SHALL show the products the card list shows (the
   matches), plus each product or external feed that a match reads directly or that directly reads a
   match (the context), and no other node
   - `email`: matches `marketing.campaign_audience v1.0.0` and `ordering.customers v1.0.0`; context
     `ordering.franchises`, `ordering.transactions`, `recommendations.next_cookie`,
     `catalog.products v2.0.0`, `marketing.franchise_campaign_summary`: 7 nodes
   - Domain `procurement`: match `procurement.supply_risk v1.0.0`; context `catalog.ingredients`,
     `catalog.products v2.0.0`, `ordering.transactions`: 4 nodes
   - Domain `catalog`: the external feed is context of `catalog.ingredients` and shows
8. The graph SHALL show an edge only when at least one of its ends is a match, so an edge between two
   context nodes is hidden
   - `email`: 6 edges, the 5 into `marketing.campaign_audience` and the 1 out of it;
     `ordering.transactions` -> `recommendations.next_cookie` (both context) is hidden
   - Domain `procurement`: 4 edges (`ingredients`, `products`, `recipe_lines`, `transactions`)
9. The graph SHALL show a domain bubble only while it holds a shown node
   - Domain `procurement`: the bubbles `procurement`, `catalog`, `ordering`; not `marketing` or
     `recommendations`
10. The graph SHALL draw a context node faded, set apart from the matches
11. WHEN the shown nodes change THEN the graph SHALL lay itself out again around them and fit them in view;
    WHILE the system asks for reduced motion it SHALL do so without animation
12. IF no product matches THEN the graph area SHALL show `No product matches.` in place of the graph, and
    clearing the search and filters SHALL bring the whole graph back

### S3: Select a product to learn about it (P1)

Selecting a product answers what it is and lights up its lineage.

**Acceptance Criteria**

13. WHEN the reader clicks or taps a product node THEN the graph SHALL select it and light up its full
    chain: every node it reads from, directly or not, every node that reads from it, directly or not, and
    the edges on those paths; every other node and edge SHALL fade
    - `catalog.products v2.0.0`: 6 nodes (itself, `catalog.ingredients`, `catalog.supplier-feed`,
      `marketing.campaign_audience`, `marketing.franchise_campaign_summary`,
      `procurement.supply_risk`) and 6 edges
    - the strong case: `catalog.ingredients` -> `procurement.supply_risk` joins two lit nodes but is on no
      path through `catalog.products v2.0.0`, so it fades; so does `ordering.franchises` ->
      `marketing.franchise_campaign_summary`
    - a node that reads nothing, `ordering.customers v1.0.0`: itself, `marketing.campaign_audience`,
      `marketing.franchise_campaign_summary`, and the 2 edges between them
14. WHILE the search or filters hide part of the graph, selecting a node SHALL light up the shown members
    of its full chain, worked out on the whole lineage
15. WHEN a product node is selected THEN a detail panel SHALL show its name, id, version, status, domain,
    owners, purpose, each port's freshness as its card shows it, its Reads and its Read by, and an
    `Open card` link to `#<id>@<version>`
16. WHEN the reader uses a Reads or Read by entry in the panel THEN the graph SHALL select that product,
    if the graph shows it; IF the graph does not show it THEN the entry SHALL go to that product's card;
    an external feed's entry SHALL be plain text marked `(external feed)`
17. WHEN the reader selects the external-feed node THEN the panel SHALL show its id, version,
    `external feed` and which products read it, with its chain lit up
18. WHEN the reader clicks the empty graph, presses Escape or uses the panel's `Close` THEN the page SHALL clear
    the selection, close the panel and return every shown node and edge to full strength
19. IF the search or a filter hides the selected node THEN the selection SHALL clear and the panel close

### S3b: Select a domain to learn about it (P1)

Selecting a bubble answers what the domain is and how it sits in the mesh.

**Acceptance Criteria**

33. WHEN someone runs `task discover` THEN `discovery/index.sqlite` SHALL hold the `domains` table of door 2
    with one row per domain that holds an output contract
    - after `task up`: 5 rows; `catalog`'s description starts `Catalog owns two things: what Bakehouse can buy
      and what it sells.` and ends before `This page covers the domain.`
    - the strong case: a description whose README lines wrap mid-sentence reads as one line, with no newline
34. IF a domain has no `README.md`, or one with no paragraph after its title, THEN its row SHALL hold NULL in
    the missing fields, the build SHALL exit 0, and the panel SHALL say `No README for this domain.`
35. WHEN the reader clicks or taps a domain bubble away from its products THEN the graph SHALL select the
    domain: its bubble, its products, the edges into and out of it and the nodes at their other ends lit,
    everything else faded
    - `procurement`: `supply_risk`, its 4 edges, `catalog.ingredients`, `catalog.products v2.0.0`,
      `ordering.transactions`
36. WHEN a domain is selected THEN the panel SHALL show its name, its description, a link to its README, its
    owner teams (the owners of its contracts), its products, the domains and external feeds it reads from,
    the domains that read it, and how many of its ports are fresh at build; each product and domain in the
    panel SHALL select that product or domain when used
    - `catalog`: products `ingredients`, `products v1.0.0`, `products v2.0.0`; reads from
      `catalog.supplier-feed (external feed)`; read by `marketing`, `procurement`, `recommendations`;
      owners `catalog-team`
    - `marketing`: reads from `catalog`, `ordering`, `recommendations`; read by nobody
37. WHEN the reader drags a bubble (criterion 28) THEN the graph SHALL not select it; a press with no movement SHALL
    still select the domain (criterion 35) (the sentence was cut off in the approved plan; completed by the user,
    2026-11-01, checks phase: "…still select the domain (Recommended)")

### S4: The page around it (P1)

**Acceptance Criteria**

20. The page SHALL load nothing from the network: no `src` or `href` that starts with `http:`, `https:` or
    `//`, no Mermaid, and Cytoscape.js inlined as door 1 gives it, the same bytes as the vendored file
21. WHEN the page is opened straight from disk with the network off THEN it SHALL draw the graph
    and every criterion of S1 to S3 SHALL hold; IF drawing the graph throws THEN the graph area SHALL show
    `The lineage graph could not be drawn; each card's Reads and Read by list the same links.` and search,
    filters and links SHALL work as before
22. The meshportal README SHALL describe the graph: domain bubbles, the search and filters shrinking it, a
    product or domain selection and its panel, the `domains` table in the index table list, drawn by Cytoscape.js inlined in the page, so it needs no network;
    `.specs/STATE.md` SHALL hold AD-014, which supersedes AD-012 in part (the renderer and its trade-off
    that the graph needs internet access)
23. WHILE the window is 390 px wide the page SHALL not scroll sideways, the panel SHALL sit below the graph
    and every graph control SHALL be reachable; at 1280 px the panel SHALL sit beside the graph
24. WHEN the reader turns the mouse wheel over the graph THEN the page SHALL scroll, not the graph zoom;
    Ctrl or Cmd with the wheel, and a trackpad pinch, SHALL zoom around the pointer; the `−` and `+` controls
    SHALL zoom, `Fit` SHALL fit the shown nodes in view, and dragging the background SHALL pan
25. The page SHALL escape every value the graph and the panel draw, as it does in the cards
26. The whole portal SHALL look like a bakery, not the graph alone: a striped crust-and-cream awning with a
    scalloped edge across the top of the page; the title and headings in an old-style serif from the system
    (`"Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif`, no web font: the page
    runs local); each card a recipe card topped with its domain's hue; status and owners as price-tag labels;
    the graph on a baking-paper dot grid. The page keeps its flour-cream background (`#fbf8f3` light,
    `#17140f` dark) and crust-brown accent (`#8a4b12` light, `#e8b074` dark), and adds only the five colours
    of criterion 4
32. The cards SHALL keep every fact, label and anchor that discoverability's checks C47 to C58 prove; only their
    look changes

## Out of scope

| Excluded | Why |
| --- | --- |
| Bubble Sets (`bubblesets-js`) for the bubbles | a second library to vendor; the field outline of criterion 38 looks the same on this mesh in about 200 lines of our own (user chose C) |
| Pinning a dragged node | Obsidian lets go on release; `Reset layout` brings the row places back (criterion 29) |
| A web font for the bakery headings | the portal runs local; a font file inlined would add to the page for a heading face the system already has |
| Clicking a bubble to filter by domain | the Domain filter already does it, and the graph follows it (criterion 7) |
| Column-level lineage | as in discoverability: meshkit matches upstream columns by name only |
| The selection in the address | `#<id>@<version>` already opens a card; a second address form for a selection would need its own parsing rules |
| Changing the cards or the search | the graph follows them; neither changes |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| The renderer | Cytoscape.js 3.30.4; positions from `graph.js`'s forces, drawn through Cytoscape's `preset` layout | user, 2026-11-01: "Cytoscape.js (Recommended)"; the layout is ours since `cose` failed in the sample | y |
| The bubble's shape | a field outline, option C of the four tried side by side (ellipse, smoothed hull, field outline, Bubble Sets) | user, 2026-11-01: "i like C" | y |
| The graph's style | Obsidian's graph: dots, forces, hover neighbours, drag that pulls the rest; the domains as bubbles around their dots | user, 2026-11-01: "obsidian graphs + bubble for the domains" and "Can you give the sense of gravity as well? Similar to an obsidian graph" | y |
| The bakery look | the whole portal, criterion 26 | user, 2026-11-01: "The bakery feel should be given to the whole mesh portal, not the graphs only." | y |
| Hover | criterion 31 on a pointer; touch has none and selection covers it | Obsidian's graph does it | n |
| The network | none: the portal runs from disk | user, 2026-11-01: "The portal is meant to run local only." | y |
| How the renderer reaches the page | vendored into `meshportal/src/meshportal/portal/` and inlined into `index.html` (door 1); the page grows from about 161 KB to about 535 KB | follows from running local only; one file to send a colleague, as today | n |
| What the search and filters leave in the graph | the matches plus their direct neighbours, faded, as context | user, 2026-11-01: "Matches + 1-hop context" | y |
| How much lineage a selection lights up | the full chain, transitively, both ways | user, 2026-11-01: "Full chain (Recommended)" | y |
| What the detail panel holds | a summary and `Open card`, not the full card | user, 2026-11-01: "Summary + Open card (Recommended)" | y |
| Where a domain's description comes from | the first paragraph of `<domain>/README.md`, stored in the index (door 2) | user, 2026-11-01: "README first paragraph (Recommended)" | y |
| The external feed's place | outside every bubble: it is a source outside the mesh, though its ACL contract sits in `catalog/` | the same rule as discoverability's external-feed node | n |
| Domain colours | bakery colours (criteria 4 and 26), set as CSS colour tokens for light and dark, given to the domains in name order | user, 2026-11-01: "The portal's colour pallethe should remind users of a bakery."; the page's cream and crust-brown already do, so they stay; mint icing in place of cocoa, whose hue (22°) sits too near wheat crust (36°) | y |
| Node labels | `<id>` without the domain prefix, and `v<version>`, inside the bubble that names the domain; the panel shows the full id | in the sample, full ids made the rows too wide to read at fit | n |
| Spacing and forces | sparse (user, 2026-11-01: "can you make sparse?"): every two dots of a domain joined by a spring resting at 100 units, five times stiffer when stretched; edges across domains resting at 200; push between dots 600, halved inside a domain; 40 units kept between domains; the upstream pull aims at a domain's mean depth; row places 150 apart in a group, 230 between rows; the graph area 38rem high, widening past the page's column to at most 90rem from 64rem up | tuned under Node on the mesh until each domain's dots sat 70 to 122 apart, close enough for one bubble and far enough for labels | n |
| Edge labels | the input name shows only on a lit edge | in the sample, 18 input names piled up where edges meet | n |
| Which edges are on a selection's chain | an edge into a node of the upstream side, or out of a node of the downstream side, so a shortcut edge between the two sides fades | lineage means paths through the selected product (criterion 13, strong case) | n |
| A deprecated version that a filter hides | follows criterion 7 like any product: `Status: active` hides `catalog.products v1.0.0` unless it is context | the graph mirrors the cards | n |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - the product matches the source

## Sources

- `samples/portal-sample.html` (published as https://claude.ai/artifact/Kc7e5GFkrvu4n28SxqnQvM, version 5) - non-binding - the working sample the user steered the plan with, 2026-11-01; its search is a plain word match and it loads Cytoscape from a CDN. The criteria hold what it settled; where they differ, the criteria win
- `samples/bubble-shapes.html` (https://claude.ai/artifact/MHcoZuBz8TV5ErTiHex2pp) - non-binding - the four bubble shapes compared; the user chose C

- User, 2026-11-01: "The portal is meant to run local only." - binding - settles door 1 and criteria 20-21
- User request, 2026-11-01 (this conversation): domain bubbles, an interactive graph, the graph shrinking to the search - binding - it settles S1, S2 and S3; no capture comes with it
- `.specs/features/discoverability/plan.md` - criteria 48, 49, 52 and door 4 - binding - the page this changes: a single file opened from disk, the graph-failed message; its one pinned external script goes (door 1)
