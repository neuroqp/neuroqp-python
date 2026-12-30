"""Public error reports for unreadable binary results."""

from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from neuroqp import InvalidExportError, open_export
from tests.export_factory import full_export

MATCH = "classification/matches/dapi-neun/slices/slice-1.npz"
CLASSIFICATION = "classification/stainings/staining-1/results/slices/slice-1.npz"


@pytest.mark.parametrize("size", [0, 300])
def test_incomplete_result_archive(tmp_path: Path, size: int) -> None:
    root = full_export(tmp_path)
    path = root / MATCH
    path.write_bytes(path.read_bytes()[:size])

    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.match("dapi-neun").load_result("slice-1")
    (issue,) = caught.value.report.issues
    assert (issue.path, issue.code) == (MATCH, "invalid_npz")


def test_single_array_instead_of_archive(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    with (root / CLASSIFICATION).open("wb") as stream:
        np.save(stream, np.array([1, 2], dtype=np.int32), allow_pickle=False)

    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.for_staining("DAPI").load_results()
    (issue,) = caught.value.report.issues
    assert (issue.path, issue.code) == (CLASSIFICATION, "invalid_npz")


def test_non_array_member(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    with ZipFile(root / CLASSIFICATION, "w") as archive:
        archive.writestr("cell_ids.npy", b"incomplete")

    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.for_staining("DAPI").load_result("slice-1")
    (issue,) = caught.value.report.issues
    assert (issue.path, issue.code, issue.field) == (
        CLASSIFICATION,
        "invalid_array",
        "cell_ids",
    )


def test_corrupt_match_scalar(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    path = root / MATCH
    with ZipFile(path) as archive:
        scalar = archive.read("schema_version.npy")
    # Damage the stored scalar while keeping the original ZIP checksum.
    path.write_bytes(path.read_bytes().replace(scalar, bytes(len(scalar))))

    with open_export(root) as export:
        assert export.classification is not None
        with pytest.raises(InvalidExportError) as caught:
            export.classification.match("dapi-neun").load_result("slice-1")
    (issue,) = caught.value.report.issues
    assert (issue.path, issue.code, issue.field) == (
        MATCH,
        "invalid_array",
        "schema_version",
    )
