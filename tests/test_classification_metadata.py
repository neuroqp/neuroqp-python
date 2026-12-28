"""Required v2 classification identities and result indexes."""

import json
from pathlib import Path

from neuroqp import validate_export
from tests.export_factory import full_export, write_json

MANIFEST = "classification/manifest.json"
INDEX = "classification/stainings/staining-1/results/index.json"
MATCH = "classification/matches/dapi-neun/match.json"


def test_missing_manifest_identities_and_exclusions(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    manifest = json.loads((root / MANIFEST).read_text())
    del manifest["stainings"][0]["classifier"]
    manifest["stainings"][0]["staining"] = None
    del manifest["stainings"][0]["exclusions"][0]["sliceId"]
    del manifest["matches"][0]["exclusions"]
    write_json(root / MANIFEST, manifest)

    match = json.loads((root / MATCH).read_text())
    match["slices"][0]["sliceId"] = "unknown"
    write_json(root / MATCH, match)

    issues = validate_export(root).issues
    assert any(i.path == MATCH and i.code == "invalid_reference" for i in issues)
    fields = {
        issue.field
        for issue in issues
        if issue.path == MANIFEST and issue.code == "invalid_field"
    }
    assert {
        "stainings.0.classifier",
        "stainings.0.staining",
        "matches.0.exclusions",
        "stainings.0.exclusions.0.sliceId",
    } <= fields


def test_missing_index_fields_identify_each_member(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    index = json.loads((root / INDEX).read_text())
    del index["slices"]
    index["classifier"] = None
    write_json(root / INDEX, index)
    match = json.loads((root / MATCH).read_text())
    match["slices"] = None
    del match["stainingA"]
    write_json(root / MATCH, match)

    fields = {
        (issue.path, issue.field)
        for issue in validate_export(root).issues
        if issue.code == "invalid_field"
    }
    assert {
        (INDEX, "slices"),
        (INDEX, "classifier"),
        (MATCH, "slices"),
        (MATCH, "stainingA"),
    } <= fields


def test_selected_classifier_requires_manifest_entry(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    manifest = json.loads((root / MANIFEST).read_text())
    manifest["stainings"] = []
    write_json(root / MANIFEST, manifest)

    assert any(
        issue.path == MANIFEST
        and issue.field == "stainings"
        and issue.code == "inconsistent_reference"
        for issue in validate_export(root).issues
    )


def test_manifest_classifier_requires_selection(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    for path in (root / "manifest.json", root / "project/export.json"):
        metadata = json.loads(path.read_text())
        metadata["selectedClassifierHeadIdsByStaining"] = {}
        write_json(path, metadata)

    assert any(
        issue.path == MANIFEST
        and issue.field == "stainings.0.classifier"
        and issue.code == "inconsistent_reference"
        for issue in validate_export(root).issues
    )
