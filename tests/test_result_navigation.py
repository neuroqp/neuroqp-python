import json
from pathlib import Path

import pytest

from neuroqp import ClosedExportError, open_export
from tests.export_factory import full_export, write_json


def test_empty_result_indexes_still_require_an_open_export(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    for path in (
        root / "classification/stainings/staining-1/results/index.json",
        root / "classification/matches/dapi-neun/match.json",
    ):
        index = json.loads(path.read_text())
        index["slices"] = []
        write_json(path, index)

    with open_export(root) as export:
        assert export.classification is not None
        classification = export.classification.for_staining("DAPI")
        match = export.classification.match("dapi-neun")

    with pytest.raises(ClosedExportError):
        classification.load_results()
    with pytest.raises(ClosedExportError):
        match.load_results()
