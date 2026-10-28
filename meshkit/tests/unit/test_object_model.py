"""The class diagrams in docs/developer/objects.md match the code (meshkit/tools/object_model.py)."""

import importlib.util
import sys
from pathlib import Path

import pytest
from meshkit.layout import Product
from meshkit.records import RunContext

TOOL = Path(__file__).resolve().parents[2] / "tools" / "object_model.py"
_spec = importlib.util.spec_from_file_location("object_model", TOOL)
object_model = importlib.util.module_from_spec(_spec)
sys.modules["object_model"] = object_model
_spec.loader.exec_module(object_model)


def test_objects_md_diagrams_match_the_code():
    assert object_model.main(["--check"]) == 0, "run: uv run python meshkit/tools/object_model.py"


def test_a_hand_edit_inside_the_markers_is_undone():
    doc = object_model.DOC.read_text()
    edited = doc.replace("        accepted: int\n", "        accepted: str\n", 1)
    assert edited != doc
    assert object_model.generate(edited) == doc


def test_a_missing_marker_fails():
    doc = object_model.DOC.read_text().replace("<!-- /object-model:meshkit -->", "")
    with pytest.raises(object_model.Problem, match="object-model:meshkit"):
        object_model.generate(doc)


class _Holder:
    def __init__(self, product: Product) -> None:
        self.product = product
        self.ctx = RunContext("id", None, None)
        self.count: int | None = None
        self.other = 3


def test_init_attributes_take_their_type_from_parameter_annotation_or_constructor():
    assert object_model.init_attributes(_Holder) == [
        ("product", Product, False),
        ("ctx", RunContext, True),
        ("count", int | None, False),
        ("other", None, False),
    ]


def test_a_base_class_the_tool_cannot_draw_fails():
    class Odd(dict):
        pass

    with pytest.raises(object_model.Problem, match="extends dict"):
        object_model.stereotype(Odd)


def test_a_third_party_class_meshkit_imports_but_the_list_leaves_out_fails(monkeypatch):
    monkeypatch.delitem(object_model.THIRD_PARTY, "datacontract.data_contract.DataContract")
    with pytest.raises(object_model.Problem, match="DataContract; list it in THIRD_PARTY"):
        object_model.check_third_party()


def test_a_listed_member_meshkit_never_reads_fails(monkeypatch):
    path = "open_data_contract_standard.model.SchemaObject"
    monkeypatch.setitem(object_model.THIRD_PARTY, path, [*object_model.THIRD_PARTY[path], "quality"])
    with pytest.raises(object_model.Problem, match=r"never reads \.quality \(SchemaObject\)"):
        object_model.check_third_party()


def test_a_listed_member_that_does_not_exist_fails(monkeypatch):
    monkeypatch.setitem(object_model.THIRD_PARTY, "datacontract.model.run.Check", ["name", "verdict"])
    with pytest.raises(object_model.Problem, match="Check has no field or method verdict"):
        object_model.check_third_party()


def test_a_listed_class_nothing_reaches_any_more_fails(monkeypatch):
    monkeypatch.setitem(object_model.NOT_DRAWN, "datacontract.model.breaking.Perspective", "unused")
    with pytest.raises(object_model.Problem, match="Perspective is neither named by meshkit nor reached"):
        object_model.check_third_party()
