"""MK-14: one failure type rendering one line naming product, port, contract, guarantee."""

from pathlib import Path

from meshkit.errors import GuaranteeBroken


def test_full_message_names_product_port_contract_guarantee_and_detail():
    err = GuaranteeBroken(
        "unique",
        "duplicate key 'b1' in column id",
        product="orders",
        port="orders_v1.orders",
        contract=Path("ordering/orders/contracts/orders.v1.odcs.yaml"),
    )
    assert str(err) == (
        "orders.orders_v1.orders [ordering/orders/contracts/orders.v1.odcs.yaml] "
        "broke unique: duplicate key 'b1' in column id"
    )


def test_absent_contract_drops_the_brackets():
    err = GuaranteeBroken("storage", "database is locked", product="orders", port="orders_v1.orders")
    assert str(err) == "orders.orders_v1.orders broke storage: database is locked"


def test_absent_product_and_port_leaves_only_contract_and_guarantee():
    err = GuaranteeBroken("contract lint", "missing apiVersion", contract=Path("a.odcs.yaml"))
    assert str(err) == "[a.odcs.yaml] broke contract lint: missing apiVersion"


def test_absent_port_keeps_the_product_alone():
    err = GuaranteeBroken("ownership", "no owner", product="orders", contract=Path("a.odcs.yaml"))
    assert str(err) == "orders [a.odcs.yaml] broke ownership: no owner"


def test_absent_detail_drops_the_colon():
    err = GuaranteeBroken("placement", product="orders")
    assert str(err) == "orders broke placement"


def test_fields_are_kept_on_the_exception():
    path = Path("a.odcs.yaml")
    err = GuaranteeBroken("unique", "dup", product="p", port="s.o", contract=path)
    assert (err.guarantee, err.detail, err.product, err.port, err.contract) == (
        "unique",
        "dup",
        "p",
        "s.o",
        path,
    )
    assert isinstance(err, Exception)
