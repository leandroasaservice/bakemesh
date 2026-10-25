"""Product discovery from its folder: <root>/<domain>/<product> (MK-02 path rule, MK-19 root-relative paths)."""

from pathlib import Path

from meshkit.layout import Product


def make_product(tmp_path: Path, contract_names: list[str]) -> Product:
    product_dir = tmp_path / "catalog" / "products"
    contracts = product_dir / "contracts"
    contracts.mkdir(parents=True)
    for name in contract_names:
        (contracts / name).write_text("")
    return Product(product_dir)


def test_root_domain_and_name_come_from_the_folder_position(tmp_path):
    product = make_product(tmp_path, [])
    assert product.root == tmp_path
    assert product.domain == "catalog"
    assert product.name == "products"
    assert product.dir == tmp_path / "catalog" / "products"


def test_contracts_are_sorted_by_file_name(tmp_path):
    product = make_product(tmp_path, ["products.v2.odcs.yaml", "products.v1.odcs.yaml"])
    assert [p.name for p in product.contracts] == [
        "products.v1.odcs.yaml",
        "products.v2.odcs.yaml",
    ]


def test_contracts_lists_only_odcs_yaml_files(tmp_path):
    product = make_product(tmp_path, ["products.v1.odcs.yaml", "notes.md", "other.yaml"])
    assert [p.name for p in product.contracts] == ["products.v1.odcs.yaml"]


def test_transform_path_uses_the_contract_stem_and_object_name(tmp_path):
    product = make_product(tmp_path, [])
    contract = product.dir / "contracts" / "products.v2.odcs.yaml"
    assert product.transform_path(contract, "products") == (
        product.dir / "transform" / "products.v2" / "products.sql"
    )


def test_resolve_is_relative_to_the_mesh_root(tmp_path):
    product = make_product(tmp_path, [])
    assert product.resolve("ordering/transactions/contracts/t.v1.odcs.yaml") == (
        tmp_path / "ordering" / "transactions" / "contracts" / "t.v1.odcs.yaml"
    )
