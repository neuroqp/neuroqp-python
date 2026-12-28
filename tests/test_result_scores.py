"""Score domains are checked when v2 result arrays are loaded."""

import json
from pathlib import Path

import numpy as np
import pytest

from neuroqp import InvalidExportError, open_export
from tests.export_factory import full_export, write_json

RESULTS = Path("classification/stainings/staining-1/results")
CLASSIFICATION = RESULTS / "slices/slice-1.npz"
MATCH = Path("classification/matches/dapi-neun/slices/slice-1.npz")


def _replace(path: Path, **changes: list[float]) -> None:
    with np.load(path, allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in archive.files if key != "staining"}
        if "staining" in archive.files:
            arrays["staining"] = np.array(["DAPI"])
    for key, values in changes.items():
        arrays[key][:] = values
    np.savez(path, **arrays)


@pytest.mark.parametrize("scores", [[np.nan, 0.8], [-0.1, 0.8], [0.2, 2.7]])
def test_invalid_probabilities_despite_consistent_mask(
    tmp_path: Path, scores: list[float]
) -> None:
    root = full_export(tmp_path)
    _replace(root / CLASSIFICATION, intensities=scores)
    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.for_staining("DAPI").load_result("slice-1")
    issue = caught.value.report.issues[0]
    assert (issue.code, issue.field) == ("invalid_array", "intensities")


@pytest.mark.parametrize(("stored", "indexed"), [(np.nan, None), (1.0, 1.00000001)])
def test_invalid_classification_cutoff(
    tmp_path: Path, stored: float, indexed: float | None
) -> None:
    root = full_export(tmp_path)
    index_path = root / RESULTS / "index.json"
    index = json.loads(index_path.read_text())
    index["slices"][0].update(threshold=indexed, onCount=0, offCount=2)
    write_json(index_path, index)
    _replace(root / CLASSIFICATION, threshold=[stored], is_on=[0, 0])
    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.for_staining("DAPI").load_result("slice-1")
    assert caught.value.report.issues[0].field == "threshold"


@pytest.mark.parametrize("field", ["overlap_fraction_min", "iou"])
def test_nan_match_score(tmp_path: Path, field: str) -> None:
    root = full_export(tmp_path)
    _replace(root / MATCH, **{field: [np.nan]})
    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.match("dapi-neun").load_result("slice-1")
    issue = caught.value.report.issues[0]
    assert (issue.code, issue.field) == ("invalid_fraction", field)


def test_score_endpoints_and_missing_match_coordinates(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    _replace(root / CLASSIFICATION, intensities=[0, 1])
    _replace(root / MATCH, iou=[1], centroids_x_a=[np.nan], centroids_y_a=[np.nan])
    with open_export(root) as export:
        assert export.classification is not None
        result = export.classification.for_staining("DAPI").load_result("slice-1")
        assert result.probabilities.tolist() == [0, 1]
        match = export.classification.match("dapi-neun").load_result("slice-1")
        assert np.isnan(match.centroids_a).all()
