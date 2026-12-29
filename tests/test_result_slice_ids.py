from dataclasses import replace
from pathlib import Path

import numpy as np

from neuroqp import ClassificationResults, open_export
from tests.export_factory import full_export


def test_slice_labels_keep_row_order_and_width_across_empty_slices(
    tmp_path: Path,
) -> None:
    with open_export(full_export(tmp_path)) as export:
        assert export.classification is not None
        first = export.classification.for_staining("DAPI").load_result("slice-1")

    empty = replace(
        first,
        metadata=first.metadata.model_copy(update={"slice_id": "long-empty-id"}),
        cell_ids=first.cell_ids[:0],
        centroids=first.centroids[:0],
        probabilities=first.probabilities[:0],
        is_positive=first.is_positive[:0],
    )
    last = replace(first, metadata=first.metadata.model_copy(update={"slice_id": "左"}))
    results = ClassificationResults.from_results((first, empty, last))

    assert results.slice_ids.tolist() == ["slice-1", "slice-1", "左", "左"]
    assert results.slice_ids.dtype == np.dtype("U13")
    assert results.by_slice["long-empty-id"] is empty
