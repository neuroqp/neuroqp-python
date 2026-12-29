import json
import shutil
from pathlib import Path

from neuroqp import open_export, validate_export
from tests.export_factory import MINIMAL, full_export, write_json


def test_out_of_range_timestamps_report_both_fields(tmp_path: Path) -> None:
    root = shutil.copytree(MINIMAL, tmp_path / "export")
    path = root / "project/export.json"
    metadata = json.loads(path.read_text())
    metadata.update(exportedAt="0001-01-01T00:00:00+12:00", expiresAt=1e38)
    write_json(path, metadata)

    report = validate_export(root)
    assert {(i.path, i.field, i.code) for i in report.issues} == {
        ("project/export.json", "exportedAt", "invalid_field"),
        ("project/export.json", "expiresAt", "invalid_field"),
    }


def test_offset_and_fractional_milliseconds_normalize_to_utc(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    path = root / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["exportedAt"] = "2026-07-28T17:30:00+05:30"
    write_json(path, manifest)
    path = root / "classification/stainings/staining-1/classifier.json"
    data = json.loads(path.read_text())
    data["createdAt"] = 1785240000000.125
    write_json(path, data)

    with open_export(root) as export:
        assert export.exported_at.isoformat() == "2026-07-28T12:00:00+00:00"
        assert export.classification is not None
        classifier = export.classification.for_staining("DAPI").classifier
        assert classifier.created_at.isoformat() == "2026-07-28T12:00:00.000125+00:00"
