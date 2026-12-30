import json
import shutil
from pathlib import Path

import pytest

from neuroqp import open_export, validate_export
from tests.export_factory import MINIMAL, full_export, write_json


def _update(path: Path, **fields: object) -> None:
    write_json(path, {**json.loads(path.read_text()), **fields})


def _data_export(tmp_path: Path) -> Path:
    root = shutil.copytree(MINIMAL, tmp_path / "data-only")
    _update(root / "project/project.json", atlasId="atlas-1")
    return root


@pytest.mark.parametrize("module", ["data", "classification"])
def test_project_atlas_id_without_registration(tmp_path: Path, module: str) -> None:
    if module == "data":
        root = _data_export(tmp_path)
    else:
        root = full_export(tmp_path)
        shutil.rmtree(root / "data")
        shutil.rmtree(root / "registration")
        _update(root / "manifest.json", includedModules=[module], atlas=None)
        _update(root / "project/export.json", requestedModules=[module])

    with open_export(root) as export:
        assert export.project.atlas_id == "atlas-1"
        assert export.atlas is None
        assert export.registration is None


def test_conflicting_atlas_id_without_registration(tmp_path: Path) -> None:
    root = _data_export(tmp_path)
    _update(
        root / "manifest.json",
        atlas={"id": "other", "key": "atlas", "version": "v1", "name": "Atlas"},
    )
    assert {issue.code for issue in validate_export(root).issues} == {
        "inconsistent_atlas"
    }


def test_registration_requires_manifest_atlas_for_configured_id(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    _update(root / "manifest.json", atlas=None)
    assert any(
        issue.code == "inconsistent_atlas" and issue.field == "atlasId"
        for issue in validate_export(root).issues
    )
