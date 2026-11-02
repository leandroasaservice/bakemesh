"""BH-15 / BH-17 mesh-level checks. Not parallel-safe: `task up` rebuilds the shared warehouse.

BH-15: `task up` on a clean checkout installs the workspace, runs every generator, then runs the ten products in a
fixed order and exits 0. BH-17: no domain file outside `tests/` imports anything but meshkit, the standard library
and duckdb, and none implements a contract check (no `datacontract`, no quarantine or rule logic).
"""

import ast
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import load

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = ("catalog", "ordering", "recommendations", "marketing", "procurement")

# BH-15, verbatim, then procurement (which reads only Catalog and Ordering).
PRODUCT_ORDER = [
    "catalog/ingredients",
    "catalog/products",
    "ordering/franchises",
    "ordering/customers",
    "ordering/transactions",
    "recommendations/product_affinity",
    "recommendations/next_cookie",
    "marketing/campaign_audience",
    "marketing/franchise_campaign_summary",
    "procurement/supply_risk",
]
RUN_COMMANDS = [f"uv run python {product}/run.py" for product in PRODUCT_ORDER]


# --- the BH-17 scanner -----------------------------------------------------------------------------------------------

ALLOWED_IMPORTS = {"meshkit", "duckdb"} | set(sys.stdlib_module_names)
RULE_FUNCTION = re.compile(r"^_*(check|validate|enforce|verify|assert)", re.IGNORECASE)
# What a contract rule looks like when written as SQL: a constraint or a quarantine of rows.
SQL_RULE = re.compile(
    r"\bCHECK\s*\(|\bPRIMARY\s+KEY\b|\bUNIQUE\b|\bNOT\s+NULL\b|\bCONSTRAINT\b|\berror\s*\(|quarantine", re.IGNORECASE
)
SQL_COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)


def _sql_findings(code: str) -> list[str]:
    return [f"rule logic in SQL: {m.group(0)!r}" for m in SQL_RULE.finditer(SQL_COMMENT.sub(" ", code))]


def _import_findings(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        modules = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        modules = ["." * node.level + (node.module or "")]
    else:
        return []
    found = []
    for module in modules:
        if module.split(".")[0] not in ALLOWED_IMPORTS:
            found.append(f"imports {module!r}, not meshkit, the standard library or duckdb")
        if module.split(".")[0] == "re":
            found.append("imports re: pattern rules belong to the contract")
    return found


def _check_findings(node: ast.AST) -> list[str]:
    found = []
    if isinstance(node, ast.Assert):
        found.append("assert statement (a check)")
    if isinstance(node, ast.Raise) and not (
        isinstance(node.exc, ast.Call) and getattr(node.exc.func, "id", None) == "SystemExit"
    ):
        found.append("raises something other than SystemExit (a check)")
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and RULE_FUNCTION.match(node.name):
        found.append(f"function {node.name!r} reads as a check")
    return found


def _rule_findings(node: ast.AST) -> list[str]:
    found = []
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        found.extend(_sql_findings(node.value))
    for name in (getattr(node, "id", None), getattr(node, "attr", None)):
        if name and "quarantine" in name.lower():
            found.append(f"uses {name!r}: quarantine is meshkit's")
    return found


def scan_python(source: str) -> list[str]:
    """Violations of BH-17 in one Python file's source."""
    found = ["references datacontract"] if "datacontract" in source.lower() else []
    for node in ast.walk(ast.parse(source)):
        found += _import_findings(node) + _check_findings(node) + _rule_findings(node)
    return found


def scan_sql(source: str) -> list[str]:
    """Violations of BH-17 in one SQL file's source (comments may mention rules; code may not)."""
    found = ["references datacontract"] if "datacontract" in source.lower() else []
    return found + _sql_findings(source)


def domain_files(root: Path, domains=DOMAINS) -> list[Path]:
    """Every .py and .sql file under a domain folder except tests/ and hidden or cache folders."""
    files = []
    for domain in domains:
        for path in sorted((root / domain).rglob("*")):
            parts = path.relative_to(root / domain).parts
            hidden = any(p.startswith(".") or p == "__pycache__" for p in parts)
            if path.suffix in {".py", ".sql"} and "tests" not in parts and not hidden:
                files.append(path)
    return files


def scan(root: Path, domains=DOMAINS) -> dict[str, list[str]]:
    """BH-17 violations by file (relative path); empty when the domains are clean."""
    violations = {}
    for path in domain_files(root, domains):
        scanner = scan_python if path.suffix == ".py" else scan_sql
        found = scanner(path.read_text())
        if found:
            violations[path.relative_to(root).as_posix()] = found
    return violations


# --- BH-17 -----------------------------------------------------------------------------------------------------------


def test_domain_files_import_only_meshkit_the_standard_library_and_duckdb_and_hold_no_rule_logic():
    files = domain_files(ROOT)
    assert len(files) >= 20, "the scan found suspiciously few domain files"
    assert {p.name for p in files} >= {"run.py", "generate_sample.py", "products.sql"}
    assert scan(ROOT) == {}


def test_domain_projects_depend_on_meshkit_alone():
    for domain in DOMAINS:
        project = tomllib.loads((ROOT / domain / "pyproject.toml").read_text())["project"]
        assert project["dependencies"] == ["meshkit>=0.1,<0.2"], domain


@pytest.mark.parametrize(
    "source, expected",
    [
        ("import yaml\n", "imports 'yaml'"),
        ("from pandas import DataFrame\n", "imports 'pandas'"),
        ("from datacontract.data_contract import DataContract\n", "datacontract"),
        ("import re\n", "imports re"),
        ("from . import sibling\n", "imports '.'"),
        ("def validate_rows(rows):\n    return rows\n", "reads as a check"),
        ("assert x > 0\n", "assert statement"),
        ("raise ValueError('bad row')\n", "raises something other than SystemExit"),
        ("meshkit.quarantine(rows)\n", "quarantine"),
        ("SQL = 'CREATE TABLE t (a INT, CHECK (a > 0))'\n", "CHECK"),
    ],
)
def test_scanner_catches_a_planted_python_violation(source, expected):
    assert any(expected in finding for finding in scan_python(source)), scan_python(source)


@pytest.mark.parametrize(
    "source, expected",
    [
        ("SELECT * FROM datacontract_results", "datacontract"),
        ("-- fine\nCREATE TABLE t (a INT CHECK (a > 0))", "CHECK"),
        ("CREATE TABLE t (a INT NOT NULL)", "NOT NULL"),
        ("SELECT error('bad row')", "error"),
        ("SELECT * FROM ops.t__quarantine", "quarantine"),
    ],
)
def test_scanner_catches_a_planted_sql_violation(source, expected):
    assert any(expected.lower() in finding.lower() for finding in scan_sql(source)), scan_sql(source)


def test_scanner_passes_what_a_domain_may_contain():
    assert (
        scan_python("import argparse\nimport duckdb\nimport meshkit\nfrom pathlib import Path\nraise SystemExit(0)\n")
        == []
    )
    assert scan_sql("-- the contract's pattern quarantines it; the transform does not repair it\nSELECT a FROM t") == []


def test_scan_walks_domain_folders_but_skips_tests_and_hidden_folders(tmp_path):
    (tmp_path / "catalog" / "p").mkdir(parents=True)
    (tmp_path / "catalog" / "tests").mkdir()
    (tmp_path / "catalog" / ".venv").mkdir()
    (tmp_path / "catalog" / "p" / "bad.py").write_text("import pandas\n")
    (tmp_path / "catalog" / "p" / "bad.sql").write_text("SELECT 1 FROM datacontract_x")
    (tmp_path / "catalog" / "p" / "good.py").write_text("import duckdb\n")
    (tmp_path / "catalog" / "tests" / "test_x.py").write_text("import pandas\nimport datacontract\n")
    (tmp_path / "catalog" / ".venv" / "lib.py").write_text("import pandas\n")
    violations = scan(tmp_path, domains=("catalog",))
    assert set(violations) == {"catalog/p/bad.py", "catalog/p/bad.sql"}


# --- MK-37 / MK-38 on the mesh ------------------------------------------------------------------------------------


def test_every_output_contract_states_its_purpose_and_describes_every_column():
    outputs = [c for c in map(load, sorted(ROOT.glob("*/*/contracts/*.odcs.yaml"))) if not c.is_acl]
    assert len(outputs) == 12
    assert all(c.odcs.description and (c.odcs.description.purpose or "").strip() for c in outputs)
    columns = [p for c in outputs for obj in c.objects() for p in obj.properties or []]
    assert len(columns) == 98
    assert [p.name for p in columns if not (p.description or "").strip()] == []


# --- AD-016: sales reach the menu on product_id -------------------------------------------------------------------


def _inputs(path: Path) -> list[dict]:
    custom = {p["property"]: p["value"] for p in yaml.safe_load(path.read_text()).get("customProperties", [])}
    return custom.get("inputs", [])


def test_the_four_readers_of_sales_bind_transactions_v2_and_no_contract_binds_v1():
    v1, v2 = (f"ordering/transactions/contracts/transactions.v{n}.odcs.yaml" for n in (1, 2))
    readers = {
        path.relative_to(ROOT).parts[1]: [i["contract"] for i in _inputs(path) if i["name"] == "transactions"]
        for path in sorted(ROOT.glob("*/*/contracts/*.odcs.yaml"))
    }
    assert {product: c for product, c in readers.items() if c} == {
        "product_affinity": [v2],
        "next_cookie": [v2],
        "campaign_audience": [v2],
        "supply_risk": [v2],
    }
    bound = [i["contract"] for path in ROOT.glob("*/*/contracts/*.odcs.yaml") for i in _inputs(path)]
    assert v1 not in bound


def test_no_transform_joins_sales_to_the_menu_on_product_name():
    name_join = re.compile(r"\b\w+\.product_name\s*=\s*\w+\.product_name\b")
    transforms = sorted(ROOT.glob("*/*/transform/*/*.sql"))
    assert transforms
    assert [str(t.relative_to(ROOT)) for t in transforms if name_join.search(t.read_text())] == []
    key_join = re.compile(r"JOIN products AS p ON t\.product_id = p\.product_id")
    for sql in (
        "recommendations/product_affinity/transform/product_affinity.v1/product_affinity.sql",
        "recommendations/next_cookie/transform/next_cookie.v1/next_cookie.sql",
        "procurement/supply_risk/transform/supply_risk.v1/product_risk.sql",
    ):
        assert key_join.search((ROOT / sql).read_text()), sql


# --- BH-15 -----------------------------------------------------------------------------------------------------------


def test_taskfile_lists_the_products_in_bh15_order_then_discover():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    assert tasks["run"]["cmds"] == [*RUN_COMMANDS, {"task": "discover"}]  # the index is rebuilt after every run
    assert tasks["up"]["cmds"] == [{"task": "setup"}, {"task": "sample"}, {"task": "run"}]
    # every product that has a generator is generated before any product runs (`up` runs `sample` first)
    generators = [c.removeprefix("uv run python ") for c in tasks["sample"]["cmds"]]
    assert generators and all(g.endswith("/generate_sample.py") for g in generators)
    assert {Path(g).parent.as_posix() for g in generators} == {
        p for p in PRODUCT_ORDER if (ROOT / p / "generate_sample.py").exists()
    }


def test_taskfile_sample_runs_the_five_generators_in_the_bh01_order():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    # the five generators in the design's order: the catalog ones, then BH-01's franchises, customers, transactions
    assert tasks["sample"]["cmds"] == [
        "uv run python catalog/ingredients/generate_sample.py",
        "uv run python catalog/products/generate_sample.py",
        "uv run python ordering/franchises/generate_sample.py",
        "uv run python ordering/customers/generate_sample.py",
        "uv run python ordering/transactions/generate_sample.py",
    ]


def test_taskfile_formats_exactly_the_docs_it_lints():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]

    def targets(task, after):
        [command] = [c for c in tasks[task]["cmds"] if after in c]
        return [t for t in command.split(after, 1)[1].split() if not t.startswith("-")]

    linted = targets("lint:docs", " scan ")
    assert linted
    assert targets("lint:docs", " mdformat ") == linted
    assert targets("lint:fix", " mdformat ") == linted


def test_taskfile_lint_runs_the_python_sql_docs_and_contract_linters():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    assert tasks["lint"]["cmds"] == [
        {"task": "lint:python"},
        {"task": "lint:sql"},
        {"task": "lint:docs"},
        {"task": "lint:contracts"},
    ]
    assert tasks["lint:python"]["cmds"] == ["uv run ruff format --check .", "uv run ruff check ."]


def test_taskfile_lint_sql_matches_every_transform():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    [command] = tasks["lint:sql"]["cmds"]
    pattern = command.removeprefix("uv run sqlfluff lint ")
    linted = {p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern)}
    transforms = {
        p.relative_to(ROOT).as_posix() for domain in DOMAINS for p in (ROOT / domain).glob("*/transform/**/*.sql")
    }
    assert transforms and linted == transforms


def test_taskfile_lint_docs_matches_every_readme():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    [command] = [c for c in tasks["lint:docs"]["cmds"] if "pymarkdown" in c]
    targets = [t for t in command.split(" scan ", 1)[1].split() if not t.startswith("-")]
    linted = set()
    for target in targets:
        for p in ROOT.glob(target):
            linted |= {q.relative_to(ROOT).as_posix() for q in ([p] if p.is_file() else p.rglob("*.md"))}
    tracked = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*README.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout
    readmes = {line for line in tracked.splitlines() if not line.startswith(".")}
    assert readmes and readmes <= linted


def test_taskfile_lint_lints_every_contract_through_a_glob_that_matches_them_all():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    [script] = tasks["lint:contracts"]["cmds"]
    [pattern] = re.findall(r"for f in (\S+); do", script)
    assert pattern == "*/*/contracts/*.odcs.yaml"
    assert "uv run datacontract lint " in script
    contracts = {p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern)}
    on_disk = {
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*.odcs.yaml")
        if not {".venv", "node_modules"} & set(p.parts)
    }
    assert len(contracts) == 13 and contracts == on_disk, "the lint glob must match every contract in the mesh"


def test_taskfile_breaking_checks_against_main_unless_a_ref_is_given():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    assert tasks["breaking"]["cmds"] == ['uv run python -m meshkit.versioning --ref {{.REF | default "main"}}']


def test_taskfile_test_builds_the_mesh_then_runs_the_meshkit_domain_portal_and_mesh_suites():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    up, script = tasks["test"]["cmds"]
    assert up == {"task": "up"}
    [loop] = re.findall(r"for d in (.+?); do", script)
    assert loop.split() == ["meshkit/tests", "*/tests", "tests"]
    assert "uv run pytest $suites" in script
    suites = {p.relative_to(ROOT).as_posix() for glob in loop.split() for p in ROOT.glob(glob) if p.is_dir()}
    assert suites >= {
        "meshkit/tests",
        "meshportal/tests",
        "tests",
        "demos/tests",
        *(f"{domain}/tests" for domain in DOMAINS),
    }


def test_taskfile_discover_find_and_show_wrap_meshportal():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    assert tasks["discover"]["cmds"] == ["uv run python -m meshportal build"]
    assert tasks["find"]["cmds"] == ["uv run python -m meshportal search {{.CLI_ARGS}}"]
    assert tasks["show"]["cmds"] == ["uv run python -m meshportal show {{.CLI_ARGS}}"]


def test_taskfile_portal_builds_then_opens_the_page():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    assert tasks["portal"]["cmds"] == [
        {"task": "discover"},
        'uv run python -m webbrowser -t "file://{{.ROOT_DIR}}/discovery/index.html"',
    ]


def test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_order():
    clean = subprocess.run(["task", "clean"], cwd=ROOT, capture_output=True, text=True)
    assert clean.returncode == 0, clean.stderr
    assert not (ROOT / "warehouse").exists() and not (ROOT / "external").exists()
    assert not (ROOT / "discovery").exists()

    up = subprocess.run(["task", "up"], cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert up.returncode == 0, up.stderr

    commands = [line.split("] ", 1)[1] for line in up.stderr.splitlines() if line.startswith("task: [")]
    sync = commands.index("uv sync --all-packages")
    generated = [i for i, c in enumerate(commands) if c.endswith("/generate_sample.py")]
    ran = [commands.index(c) for c in RUN_COMMANDS]
    assert len(generated) == 5
    assert sync < min(generated) and max(generated) < min(ran)
    assert ran == sorted(ran), "the products ran out of BH-15 order"
    assert len([c for c in commands if c.endswith("/run.py")]) == len(PRODUCT_ORDER)
    assert commands.index("uv run python -m meshportal build") > max(ran)  # task run ends with task discover
    assert (ROOT / "discovery" / "index.sqlite").is_file() and (ROOT / "discovery" / "index.html").is_file()

    # every product left a published run behind in its domain's warehouse file
    for product in PRODUCT_ORDER:
        domain, name = product.split("/")
        con = duckdb.connect(str(ROOT / "warehouse" / f"{domain}.duckdb"), read_only=True)
        try:
            (published,) = con.execute(
                "SELECT count(*) FROM ops.runs WHERE product = ? AND status = 'published'", [name]
            ).fetchone()
        finally:
            con.close()
        assert published >= 1, product
