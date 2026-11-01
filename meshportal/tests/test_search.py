"""Search (criteria 10 to 12): what is matched, how it ranks, and that a term is always plain words."""

import pytest

from meshportal import index, search


def base(mesh, cid="catalog.base", purpose="Base product.", props=None, objects=None, **extra):
    props = props or [mesh.prop("item_id", primaryKey=True)]
    objects = objects or [mesh.obj("things", *props)]
    extra.setdefault("name", "Base")
    extra.setdefault("description", {"purpose": purpose})
    return mesh.contract(cid, cid.split(".")[0], "s", objects, **extra)


def found(mesh, term):
    return [(m.id, m.version, m.matched) for m in search.find(index.build(mesh.root), term)]


def ids(mesh, term):
    return [(m.id, m.version) for m in search.find(index.build(mesh.root), term)]


def test_matches_are_ordered_by_bm25_best_first(mesh):
    mesh.add("catalog", "a", "a.odcs.yaml", base(mesh, "catalog.a", "A scone, with a long list of other words in it."))
    mesh.add("catalog", "b", "b.odcs.yaml", base(mesh, "catalog.b", "Scone scone scone."))
    mesh.add("catalog", "c", "c.odcs.yaml", base(mesh, "catalog.c", "Nothing to see."))
    con = index.build(mesh.root)
    matches = search.find(con, "scone")
    assert [m.id for m in matches] == ["catalog.b", "catalog.a"]
    by_sqlite = [cid for (cid,) in con.execute(
        "SELECT contract_id FROM search WHERE search MATCH 'scone' ORDER BY bm25(search)"
    )]  # fmt: skip
    assert [m.id for m in matches] == by_sqlite
    assert matches[0].score < matches[1].score  # bm25: lower is better


def test_rank_ties_are_ordered_by_id_then_semver(mesh):
    for cid, version, product in [
        ("catalog.bun", "10.0.0", "b"),
        ("catalog.bun", "2.0.0", "b"),
        ("catalog.ant", "1.0.0", "a"),
    ]:
        mesh.add("catalog", product, f"{product}.v{version.split('.')[0]}.odcs.yaml",
                 base(mesh, cid, "Scone of the day.", version=version))  # fmt: skip
    assert ids(mesh, "scone") == [("catalog.ant", "1.0.0"), ("catalog.bun", "2.0.0"), ("catalog.bun", "10.0.0")]


FIELDS = [
    ("id", {"cid": "catalog.zephyr"}, "id"),
    ("name", {"name": "Zephyr"}, "name"),
    ("purpose", {"purpose": "A zephyr of data."}, "purpose"),
    ("usage", {"description": {"purpose": "Base product.", "usage": "Read the zephyr."}}, "usage"),
    ("limitations", {"description": {"purpose": "Base product.", "limitations": "No zephyr."}}, "limitations"),
    ("contract tags", {"tags": ["zephyr"]}, "tags"),
    ("port name", {"objects": "port"}, "port zephyr"),
    ("port description", {"objects": "port description"}, "port things description"),
    ("column name", {"props": "name"}, "column zephyr"),
    ("column description", {"props": "description"}, "column item_id description"),
    ("column tags", {"props": "tags"}, "column item_id tags"),
]


def field_contract(mesh, change):
    change = dict(change)
    props = [mesh.prop("item_id", primaryKey=True, description="The item.")]
    if change.get("props") == "name":
        props = [mesh.prop("zephyr", primaryKey=True, description="The item.")]
    elif change.get("props") == "description":
        props = [mesh.prop("item_id", primaryKey=True, description="The zephyr.")]
    elif change.get("props") == "tags":
        props = [mesh.prop("item_id", primaryKey=True, description="The item.", tags=["zephyr"])]
    objects = [mesh.obj("things", *props, description="The things.")]
    if change.get("objects") == "port":
        objects = [mesh.obj("zephyr", *props, description="The things.")]
    elif change.get("objects") == "port description":
        objects = [mesh.obj("things", *props, description="Every zephyr.")]
    change.pop("props", None), change.pop("objects", None)
    cid = change.pop("cid", "catalog.base")
    purpose = change.pop("purpose", "Base product.")
    return base(mesh, cid, purpose, objects=objects, **change)


def test_each_searched_field_finds_the_contract_and_is_named_in_matched(mesh):
    assert len(FIELDS) == 11
    for i, (field, change, label) in enumerate(FIELDS):
        m = type(mesh)(mesh.root / str(i))
        m.add("catalog", "base", "base.odcs.yaml", field_contract(m, change))
        result = found(m, "zephyr")
        assert len(result) == 1, field
        assert result[0][2] == [label], field


def test_a_word_outside_the_searched_fields_matches_nothing(mesh):
    doc = base(
        mesh,
        props=[mesh.prop("item_id", "timestamp", primaryKey=True, description="The item.")],
        team=[{"username": "zephyrowner", "role": "owner"}],
        servers=[
            {"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": "zephyrschema"}
        ],
    )
    path = mesh.add("catalog", "base", "base.odcs.yaml", doc)
    path.write_text("# A zephyr in the header comment.\n" + path.read_text())
    for word in ("zephyr", "zephyrowner", "timestamp", "zephyrschema"):
        assert found(mesh, word) == [], word
    assert found(mesh, "base") != []  # the contract itself is indexed


def test_matching_ignores_case(mesh):
    mesh.add("ordering", "c", "c.odcs.yaml", base(mesh, "ordering.c", "Every customer who bought."))
    assert ids(mesh, "Customer") == ids(mesh, "customer") == ids(mesh, "CUSTOMER") == [("ordering.c", "1.0.0")]


def test_matching_is_porter_stemmed(mesh):
    mesh.add("ordering", "c", "c.odcs.yaml", base(mesh, "ordering.c", "Rows of customers."))
    mesh.add("ordering", "d", "d.odcs.yaml", base(mesh, "ordering.d", "One customer per row."))
    assert ids(mesh, "customers") == ids(mesh, "customer")
    assert {i for i, _ in ids(mesh, "customer")} == {"ordering.c", "ordering.d"}


def test_every_word_must_match(mesh):
    mesh.add("marketing", "a", "a.odcs.yaml", base(mesh, "marketing.a", "A campaign per franchise."))
    mesh.add("marketing", "b", "b.odcs.yaml", base(mesh, "marketing.b", "A campaign."))
    mesh.add("marketing", "c", "c.odcs.yaml", base(mesh, "marketing.c", "A franchise."))
    assert ids(mesh, "campaign franchise") == [("marketing.a", "1.0.0")]


@pytest.mark.parametrize("term", ["(", ")", ":", "^", "-", "+", "a:b", "^scone", "-scone", "+scone", "NEAR(scone tea)",
                                  "scone*", '"scone', "col:scone", "{scone}"])  # fmt: skip
def test_fts5_syntax_is_searched_as_plain_words(mesh, term):
    mesh.add("ordering", "c", "c.odcs.yaml", base(mesh, "ordering.customers", "A scone and tea, or not near."))
    mesh.add("ordering", "d", "d.odcs.yaml", base(mesh, "ordering.d", "Nothing here."))
    con = index.build(mesh.root)
    words = search.tokens(con, term)
    expected = [m.key for m in search.find(con, " ".join(words))] if words else []
    assert [m.key for m in search.find(con, term)] == expected
    assert [m.key for m in search.find(con, "ordering.customers")] == ["ordering.customers@1.0.0"]
    for word in ("NOT", "AND", "OR", "NEAR"):
        assert [m.key for m in search.find(con, word)] == [m.key for m in search.find(con, word.lower())]
    assert [m.key for m in search.find(con, "NOT")] == ["ordering.customers@1.0.0"]
    assert search.find(con, "scone*") == search.find(con, "scone")
    assert search.find(con, '"') == []
