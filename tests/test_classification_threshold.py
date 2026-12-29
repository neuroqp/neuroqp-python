"""Classification decisions at the float32 cutoff."""

import json
from pathlib import Path

import numpy as np
import pytest

from neuroqp import ClassificationResult, InvalidExportError, open_export
from tests.export_factory import full_export, write_json

STORED = np.float32(0.7)
ABOVE = np.nextafter(STORED, np.float32(1))


def _load_result(
    tmp_path: Path,
    mask: tuple[int, int],
    *,
    indexed: float | None = 0.7,
    stored: np.float32 = STORED,
    second: np.float32 = ABOVE,
) -> ClassificationResult:
    root = full_export(tmp_path)
    index_path = root / "classification/stainings/staining-1/results/index.json"
    index = json.loads(index_path.read_text())
    entry = index["slices"][0]
    entry.update(threshold=indexed, onCount=sum(mask), offCount=2 - sum(mask))
    write_json(index_path, index)
    path = root / entry["npzPath"]
    with np.load(path, allow_pickle=False) as archive:
        coordinates = {
            key: archive[key] for key in ("cell_ids", "centroids_x", "centroids_y")
        }
    np.savez(
        path,
        **coordinates,
        intensities=np.array([STORED, second]),
        threshold=np.array([stored]),
        is_on=np.array(mask, dtype=np.uint8),
        staining=np.array(["DAPI"]),
    )
    with open_export(root) as export:
        assert export.classification is not None
        return export.classification.for_staining("DAPI").load_result("slice-1")


def test_indexed_cutoff_preserves_exported_decisions(tmp_path: Path) -> None:
    result = _load_result(tmp_path, (0, 1))
    assert result.is_positive.tolist() == [False, True]
    assert result.threshold == float(STORED)
    assert result.metadata.threshold == 0.7


def test_legacy_mask_uses_stored_cutoff(tmp_path: Path) -> None:
    result = _load_result(tmp_path, (1, 1))
    assert result.is_positive.tolist() == [True, True]


def test_null_index_requires_stored_cutoff(tmp_path: Path) -> None:
    with pytest.raises(InvalidExportError) as caught:
        _load_result(tmp_path, (0, 1), indexed=None)
    assert caught.value.report.issues[0].code == "threshold_mismatch"


def test_equal_probabilities_cannot_mix_cutoffs(tmp_path: Path) -> None:
    with pytest.raises(InvalidExportError) as caught:
        _load_result(tmp_path, (0, 1), second=STORED)
    assert caught.value.report.issues[0].code == "threshold_mismatch"


def test_adjacent_threshold_is_not_the_rounded_cutoff(tmp_path: Path) -> None:
    with pytest.raises(InvalidExportError) as caught:
        _load_result(tmp_path, (0, 1), stored=ABOVE)
    issue = caught.value.report.issues[0]
    assert (issue.code, issue.field) == ("threshold_mismatch", "threshold")
