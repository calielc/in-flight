"""The manifest is what Home Assistant and HACS read first."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_manifest() -> None:
    manifest = json.loads((ROOT / "custom_components" / "in_flight" / "manifest.json").read_text())
    assert manifest["domain"] == "in_flight"
    assert "@calielc" in manifest["codeowners"]


def test_brand_icons() -> None:
    brand = ROOT / "custom_components" / "in_flight" / "brand"
    assert (brand / "icon.png").is_file()
    assert (brand / "icon@2x.png").is_file()
