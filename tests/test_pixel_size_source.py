from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from neuroqp import open_export
from neuroqp.cli import main
from tests.export_factory import MINIMAL, write_json


def _export_with_source(tmp_path: Path, source: str) -> Path:
    root = shutil.copytree(MINIMAL, tmp_path / "export")
    path = root / "project/project.json"
    project = json.loads(path.read_text())
    project["pixelSizeSource"] = source
    write_json(path, project)
    return root


def test_pixel_size_source_preserves_additive_access(tmp_path: Path) -> None:
    with open_export(_export_with_source(tmp_path, "future_fit")) as export:
        assert export.project.pixel_size_source == "future_fit"
        assert export.project.model_extra is not None
        assert export.project.model_extra["pixelSizeSource"] == "future_fit"


def test_inspect_nominal_pixel_sizes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _export_with_source(tmp_path, "awaiting_atlas_fit")

    assert main(["inspect", str(root)]) == 0
    output = capsys.readouterr().out
    assert "Pixel size source: awaiting_atlas_fit" in output
    assert "4.2975 µm/pixel, nominal" in output
    assert "1.719 µm/pixel, nominal" in output

    assert main(["inspect", str(root), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project"]["pixelSizeSource"] == "awaiting_atlas_fit"
