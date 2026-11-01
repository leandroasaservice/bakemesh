"""Door 6: meshportal is a second workspace package that uses meshkit's public names only (AD-013)."""

import ast
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOMAINS = ("catalog", "ordering", "recommendations", "marketing", "procurement")


def test_meshportal_is_a_workspace_member_with_the_door_6_shape():
    project = tomllib.loads((ROOT / "meshportal" / "pyproject.toml").read_text())
    p = project["project"]
    assert p["name"] == "meshportal"
    assert p["requires-python"] == ">=3.12"
    assert p["dependencies"] == ["meshkit>=0.1,<0.2", "duckdb"]
    assert p["license"] == "AGPL-3.0-only"
    assert project["build-system"]["build-backend"] == "hatchling.build"
    assert project["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["src/meshportal"]
    root = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert "meshportal" in root["tool"]["uv"]["workspace"]["members"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    assert "meshportal" in {pkg["name"] for pkg in lock["package"]}
    assert (ROOT / "meshportal" / "README.md").is_file()
    assert (ROOT / "meshportal" / "src" / "meshportal" / "__main__.py").is_file()


def private_meshkit_names(source: str) -> list[str]:
    """Every meshkit name starting with ``_`` that the source imports or reads as an attribute of a meshkit module."""
    tree = ast.parse(source)
    aliases: set[str] = set()
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "meshkit":
            found += [f"{node.module}.{a.name}" for a in node.names if a.name.startswith("_")]
            found += [node.module for part in node.module.split(".") if part.startswith("_")]
            aliases |= {a.asname or a.name for a in node.names}
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "meshkit":
                    found += [a.name for part in a.name.split(".") if part.startswith("_")]
                    aliases.add((a.asname or a.name).split(".")[0])
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_") and not node.attr.startswith("__"):
            base = node.value
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name) and base.id in aliases:
                found.append(ast.unparse(node))
    return found


def test_meshportal_uses_only_public_meshkit_names():
    sources = sorted((ROOT / "meshportal" / "src").rglob("*.py"))
    assert sources
    for path in sources:
        assert private_meshkit_names(path.read_text()) == [], path


@pytest.mark.parametrize(
    "source",
    ["from meshkit.inputs import _UNITS\n", "import meshkit.inputs\nunits = meshkit.inputs._UNITS\n"],
    ids=["from-import", "attribute"],
)
def test_scanner_catches_a_planted_private_meshkit_name(source):
    assert private_meshkit_names(source) != []


def imports_meshportal(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text())):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        if any(n.split(".")[0] == "meshportal" for n in names):
            return True
    return False


def test_no_domain_or_meshkit_module_imports_meshportal(tmp_path):
    planted = tmp_path / "planted.py"
    planted.write_text("from meshportal import index\n")
    assert imports_meshportal(planted)  # the scanner sees an import
    scanned = list((ROOT / "meshkit" / "src").rglob("*.py"))
    for domain in DOMAINS:
        scanned += [p for p in (ROOT / domain).rglob("*.py") if ".venv" not in p.parts]
    assert len(scanned) > 20
    assert [p for p in scanned if imports_meshportal(p)] == []
