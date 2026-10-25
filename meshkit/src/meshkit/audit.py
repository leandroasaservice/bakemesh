"""MK-13: run datacontract-cli's own checks against the staged rows before they are published.

``datacontract test`` opens a ``type: duckdb`` database file itself, read-only, so no connection to
the domain file may be open in this process when ``staged`` is called.
"""

import copy

from datacontract.data_contract import DataContract
from datacontract.model.run import ResultEnum

from meshkit.contract import Contract
from meshkit.errors import GuaranteeBroken
from meshkit.gate import staging_schema
from meshkit.layout import Product

_FAILED = (ResultEnum.failed, ResultEnum.error)


def staged(product: Product, c: Contract) -> None:
    """Test the contract against its staging schema; raise one ``GuaranteeBroken`` naming each failed check."""
    odcs = copy.deepcopy(c.odcs)  # the loaded contract is cached and must keep pointing at the published schema
    server = odcs.servers[0]
    server.database = str(product.resolve(c.server.database).resolve())
    server.schema_ = staging_schema(c)
    run = DataContract(data_contract=odcs).test()
    if run.result not in _FAILED:
        return
    failed = [k for k in run.checks if k.result in _FAILED]
    models = {k.model for k in failed}
    port = f"{c.server.schema_}.{models.pop()}" if len(models) == 1 and None not in models else None
    detail = "; ".join(f"{k.name}: {' '.join((k.reason or '').split())}" for k in failed)
    raise GuaranteeBroken("datacontract test", detail, product=product.name, port=port, contract=c.path)
