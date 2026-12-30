import json
import shutil
from pathlib import Path

import pytest

from neuroqp import open_export, validate_export
from tests.export_factory import MINIMAL, write_json


def _export_with_scales(tmp_path: Path, whole: object, detail: object) -> Path:
    root = shutil.copytree(MINIMAL, tmp_path / "export")
    path = root / "project/project.json"
    project = json.loads(path.read_text())
    project.update(wholeSliceMicronsPerPixel=whole, detailMicronsPerPixel=detail)
    write_json(path, project)
    return root


@pytest.mark.parametrize(("whole", "detail"), [(0, -1), (True, "1e999")])
def test_invalid_pixel_sizes_report_both_fields(
    tmp_path: Path, whole: object, detail: object
) -> None:
    report = validate_export(_export_with_scales(tmp_path, whole, detail))
    assert {(i.path, i.field, i.code) for i in report.issues} == {
        ("project/project.json", "wholeSliceMicronsPerPixel", "invalid_field"),
        ("project/project.json", "detailMicronsPerPixel", "invalid_field"),
    }


def test_positive_pixel_sizes_preserve_numeric_inputs(tmp_path: Path) -> None:
    with open_export(_export_with_scales(tmp_path, 1, "0.012")) as export:
        assert export.project.whole_slice_microns_per_pixel == 1
        assert export.project.detail_microns_per_pixel == 0.012
