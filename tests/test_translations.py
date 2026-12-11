"""Every text the integration shows exists in every language, with the same placeholders."""

from __future__ import annotations

import ast
import importlib.util
import json
import re
from pathlib import Path

import yaml

from custom_components.in_flight.sensor import SENSORS

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "in_flight"
EN = json.loads((COMPONENT / "translations" / "en.json").read_text(encoding="utf-8"))


def _script() -> object:
    spec = importlib.util.spec_from_file_location("check_translations", ROOT / "scripts" / "check_translations.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_all_files_have_the_same_keys() -> None:
    script = _script()
    assert script.problems() == []
    names = {path.name for path in (COMPONENT / "translations").glob("*.json")}
    assert names == {"en.json", "nl.json", "pt-BR.json", "sv.json"}


def test_the_check_finds_differences(tmp_path: Path) -> None:
    script = _script()
    (tmp_path / "en.json").write_text(json.dumps({"a": "Hello {name}", "b": "x"}), encoding="utf-8")
    (tmp_path / "nl.json").write_text(json.dumps({"a": "Hallo", "c": "x"}), encoding="utf-8")
    assert script.problems(tmp_path) == [
        "nl.json: missing b",
        "nl.json: extra c",
        "nl.json: placeholders differ in a",
    ]
    assert script.problems(tmp_path / "nothing") == []


def test_every_error_has_a_message_with_its_placeholders() -> None:
    used: dict[str, set[str]] = {}
    for path in COMPONENT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "error" and node.args:
                key = ast.literal_eval(node.args[0])
                used[key] = {kw.arg for kw in node.keywords}
    assert used
    messages = EN["exceptions"]
    assert set(used) == set(messages)
    for key, names in used.items():
        assert set(re.findall(r"{(\w+)}", messages[key]["message"])) == names, key


def test_actions_and_entities_are_translated() -> None:
    actions = yaml.safe_load((COMPONENT / "services.yaml").read_text(encoding="utf-8"))
    assert set(actions) == set(EN["services"])
    for name, action in actions.items():
        assert set(action["fields"]) == set(EN["services"][name]["fields"])
    assert {description.translation_key for description in SENSORS} == set(EN["entity"]["sensor"])
    assert set(EN["entity"]["calendar"]) == {"flights"}
    icons = json.loads((COMPONENT / "icons.json").read_text(encoding="utf-8"))["entity"]
    assert set(icons["calendar"]) == set(EN["entity"]["calendar"])
    assert set(EN["entity"]["sensor"]["status"]["state"]) == set(SENSORS[1].options)
