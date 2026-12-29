"""Indexed NPZ members must belong to the declared result."""

import json
import shutil
from pathlib import Path

import pytest

from neuroqp import validate_export
from tests.export_factory import full_export, write_json

CLASSIFICATION = "classification/stainings/staining-1/results/index.json"
MATCH = "classification/matches/dapi-neun/match.json"


@pytest.mark.parametrize(
    ("index_path", "original", "other"),
    [
        (CLASSIFICATION, "slice-1", "slice-2"),
        (CLASSIFICATION, "staining-1", "staining-2"),
        (MATCH, "slice-1", "slice-2"),
        (MATCH, "dapi-neun", "other-pair"),
    ],
)
def test_rejects_misdirected_npz_path(
    tmp_path: Path, index_path: str, original: str, other: str
) -> None:
    root = full_export(tmp_path)
    index = json.loads((root / index_path).read_text())
    row = index["slices"][0]
    canonical = row["npzPath"]
    row["npzPath"] = canonical.replace(original, other)
    target = root / row["npzPath"]
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / canonical, target)
    write_json(root / index_path, index)

    (issue,) = validate_export(root).issues
    assert issue.path == index_path
    assert issue.field == "slices.0.npzPath"
    assert issue.code == "invalid_reference"
