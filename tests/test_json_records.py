from pathlib import Path

from neuroqp import validate_export
from tests.export_factory import full_export


def test_null_manifest_is_reported_alongside_read_errors(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    (root / "manifest.json").write_text("null")
    (root / "project/export.json").unlink()
    (root / "project/project.json").write_text("{")

    issues = validate_export(root).issues

    assert sorted((issue.path, issue.code) for issue in issues) == [
        ("manifest.json", "invalid_field"),
        ("project/export.json", "missing_member"),
        ("project/project.json", "invalid_json"),
    ]


def test_invalid_module_records_are_not_silently_skipped(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    images = "data/slices/slice-1/images.json"
    registration = "registration/slices/slice-1/atlas-registration.json"
    match = "classification/matches/dapi-neun/match.json"
    samples = "classification/stainings/staining-1/training/samples.jsonl"
    (root / images).write_text("null")
    (root / registration).write_text("[]")
    (root / match).write_text("false")
    (root / samples).write_text("  \nnull\n")

    issues = validate_export(root).issues

    assert sorted((issue.path, issue.field, issue.code) for issue in issues) == [
        (match, None, "invalid_field"),
        (samples, "line 2", "invalid_field"),
        (images, None, "invalid_field"),
        (registration, None, "invalid_field"),
    ]
