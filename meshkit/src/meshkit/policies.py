"""Governance checks that need no data: ownership, placement, classification, PII, keys, transforms, purpose
and column descriptions.

Each check returns a list of violation sentences, each naming the contract file and, where it applies,
the port or property. ``enforce`` raises one ``GuaranteeBroken`` listing all of them.
"""

from collections.abc import Sequence

from meshkit.contract import Contract, is_pii, is_restricted
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product

CLASSIFICATIONS = ("public", "internal", "restricted")


def ownership(product: Product, c: Contract) -> list[str]:
    """MK-21: an owner in the team, and the contract's domain is the product's domain folder."""
    problems = []
    team = c.odcs.team
    members = (team if isinstance(team, list) else team.members if team else None) or []
    if not any(m.role == "owner" for m in members):
        problems.append(f"{c.path.name}: no team member with role 'owner'")
    if c.domain != product.domain:
        problems.append(f"{c.path.name}: domain is {c.domain!r} but the product lives in domain {product.domain!r}")
    return problems


def placement(product: Product, c: Contract) -> list[str]:
    """MK-35: the output server is the product domain's own DuckDB file."""
    try:
        server = c.server
    except GuaranteeBroken as e:
        return [f"{c.path.name}: {e.detail}"]
    expected = f"warehouse/{product.domain}.duckdb"
    if server.type != "duckdb" or server.database != expected:
        return [
            f"{c.path.name}: server must be type duckdb with database {expected}, "
            f"found type {server.type!r} database {server.database!r}"
        ]
    return []


def classification(c: Contract) -> list[str]:
    """MK-22: every output property is classified public, internal or restricted."""
    allowed = "|".join(CLASSIFICATIONS)
    problems = []
    for obj in c.objects():
        for prop in obj.properties or []:
            where = f"{c.path.name}: property '{obj.name}.{prop.name}'"
            if not prop.classification:
                problems.append(f"{where} has no classification (expected {allowed})")
            elif prop.classification not in CLASSIFICATIONS:
                problems.append(f"{where} has classification {prop.classification!r} (expected {allowed})")
    return problems


def pii_restricted(c: Contract) -> list[str]:
    """MK-23: a property tagged pii is classified restricted."""
    return [
        f"{c.path.name}: property '{obj.name}.{prop.name}' is tagged pii but its classification is "
        f"{prop.classification!r}, not 'restricted'"
        for obj in c.objects()
        for prop in obj.properties or []
        if is_pii(prop) and not is_restricted(prop)
    ]


def primary_key(c: Contract) -> list[str]:
    """MK-05: every output port declares at least one primaryKey property."""
    return [
        f"{c.path.name}: port '{obj.name}' declares no property with primaryKey: true"
        for obj in c.objects()
        if not any(p.primaryKey for p in obj.properties or [])
    ]


def transforms_exist(product: Product, c: Contract) -> list[str]:
    """MK-02: every output port has its transform file."""
    problems = []
    for obj in c.objects():
        path = product.transform_path(c.path, obj.name)
        if not path.is_file():
            problems.append(
                f"{c.path.name}: port '{obj.name}' has no transform file {path.relative_to(product.root).as_posix()}"
            )
    return problems


def purpose(c: Contract) -> list[str]:
    """MK-37: the contract says what the product is for in a non-blank ODCS ``description.purpose``."""
    if c.odcs.description is None or not (c.odcs.description.purpose or "").strip():
        return [f"{c.path.name}: no description.purpose saying what the product is for"]
    return []


def described(c: Contract) -> list[str]:
    """MK-38: every output property has a non-blank ``description``."""
    return [
        f"{c.path.name}: property '{obj.name}.{prop.name}' has no description"
        for obj in c.objects()
        for prop in obj.properties or []
        if not (prop.description or "").strip()
    ]


def unique_input_names(contracts: Sequence[Contract]) -> list[str]:
    """MK-36: an input name is declared once across the product's contracts."""
    seen: dict[str, list[str]] = {}
    for c in contracts:
        for decl in c.inputs():
            seen.setdefault(decl.name, []).append(c.path.name)
    return [
        f"input {name!r} is declared {len(files)} times (in {', '.join(files)})"
        for name, files in seen.items()
        if len(files) > 1
    ]


def restricted_propagation(own: Sequence[Contract], upstream: dict[str, tuple[Contract, str]]) -> list[str]:
    """MK-28: a property republished under the name of an upstream restricted property is restricted too.

    ``own`` are the product's output contracts; ``upstream`` maps each input name to the upstream
    contract and the object read. Name-based on purpose: a renamed column is not tracked.
    """
    restricted_names: dict[str, list[tuple[Contract, str]]] = {}
    for contract, object_name in upstream.values():
        for prop in contract.object(object_name).properties or []:
            if is_restricted(prop):
                restricted_names.setdefault(prop.name, []).append((contract, object_name))
    problems = []
    for c in own:
        for obj in c.objects():
            for prop in obj.properties or []:
                if prop.name in restricted_names and not is_restricted(prop):
                    for up, up_object in restricted_names[prop.name]:
                        problems.append(
                            f"{c.path.name}: property '{obj.name}.{prop.name}' is classified "
                            f"{prop.classification!r}, but input {up.path.name} ({up.id}) classifies "
                            f"'{up_object}.{prop.name}' as 'restricted'"
                        )
    return problems


def enforce(product: Product, contracts: Sequence[Contract]) -> None:
    """Run every check and raise one ``GuaranteeBroken`` listing all violations.

    Output contracts get every check; ACL contracts (consumer-owned CSV feeds) only get ownership
    and the PII tag pairing, since they are not published.
    """
    problems = unique_input_names(contracts)
    for c in contracts:
        problems += ownership(product, c)
        try:
            acl = c.is_acl
        except GuaranteeBroken:
            acl = False  # surfaced by placement below
        if not acl:
            problems += placement(product, c)
            problems += classification(c)
            problems += primary_key(c)
            problems += transforms_exist(product, c)
            problems += purpose(c)
            problems += described(c)
        problems += pii_restricted(c)
    if problems:
        raise GuaranteeBroken("governance policy", "; ".join(problems), product=product.name)
