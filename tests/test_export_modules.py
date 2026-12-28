import json
import shutil
from pathlib import Path

import pytest

from neuroqp import validate_export
from tests.export_factory import MINIMAL, write_json


@pytest.mark.parametrize(
    ("member", "field"),
    [("manifest.json", "includedModules"), ("project/export.json", "requestedModules")],
)
def test_duplicate_module_reports_its_source(
    tmp_path: Path, member: str, field: str
) -> None:
    root = shutil.copytree(MINIMAL, tmp_path / "export")
    path = root / member
    metadata = json.loads(path.read_text())
    metadata[field].append("data")
    write_json(path, metadata)

    report = validate_export(root)

    assert [(issue.path, issue.field, issue.code) for issue in report.issues] == [
        (member, field, "duplicate_module")
    ]
