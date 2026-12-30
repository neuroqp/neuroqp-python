"""Safe NumPy result loading and invariant validation."""

from __future__ import annotations

import zlib
from io import BytesIO
from tokenize import TokenError
from typing import Any
from zipfile import BadZipFile

import numpy as np
from numpy.lib.npyio import NpzFile

from ._objects import _invalid
from ._results import Array, ClassificationResult, MatchResult
from ._storage import Storage, StorageError
from .models import ClassificationResultInfo, MatchResultInfo

# ZIP and NumPy header errors can surface on open or on lazy member access.
_READ_ERRORS = (
    BadZipFile,
    EOFError,
    NotImplementedError,
    OSError,
    TokenError,
    ValueError,
    zlib.error,
)


def _read_member(archive: NpzFile[Any], path: str, name: str) -> Array:
    try:
        value = archive[name]
    except (KeyError, *_READ_ERRORS) as error:
        _invalid(path, "invalid_array", str(error), name)
    # NumPy returns raw bytes for entries without an NPY header.
    if not isinstance(value, np.ndarray):
        _invalid(path, "invalid_array", "expected a NumPy array", name)
    return value


def _read_npz(storage: Storage, path: str) -> NpzFile[Any]:
    try:
        archive = np.load(BytesIO(storage.read(path)), allow_pickle=False)
    except (StorageError, *_READ_ERRORS) as error:
        _invalid(path, "invalid_npz", str(error))
    if not isinstance(archive, NpzFile):
        _invalid(path, "invalid_npz", "expected an NPZ archive")
    return archive


def _check_scores(path: str, name: str, values: Array, code: str) -> None:
    if not np.all((values >= 0) & (values <= 1)):
        _invalid(path, code, f"{name} values must be finite and in [0, 1]", name)


def _array(
    archive: NpzFile[Any],
    path: str,
    name: str,
    dtype: np.dtype[Any],
    *,
    length: int | None = None,
) -> Array:
    value = _read_member(archive, path, name)
    if value.dtype != dtype or value.ndim != 1:
        _invalid(
            path,
            "invalid_array",
            f"expected one-dimensional {dtype.name} array",
            name,
        )
    if length is not None and len(value) != length:
        _invalid(path, "array_length", f"expected {length} values", name)
    return value.copy()


def _matches_stored_threshold(indexed: float, stored: float) -> bool:
    # An overflowing JSON number must not match an infinite NPZ value.
    with np.errstate(over="raise"):
        try:
            return float(np.float32(indexed)) == stored
        except FloatingPointError:
            return False


def _load_classification(
    storage: Storage, info: ClassificationResultInfo
) -> ClassificationResult:
    archive = _read_npz(storage, info.npz_path)
    try:
        cell_ids = _array(archive, info.npz_path, "cell_ids", np.dtype("int32"))
        length = len(cell_ids)
        sorted_ids = np.sort(cell_ids)
        if np.any(sorted_ids[1:] == sorted_ids[:-1]):
            _invalid(
                info.npz_path,
                "duplicate_cell_id",
                "cell IDs must be unique within a classification result",
                "cell_ids",
            )
        del sorted_ids
        x = _array(
            archive,
            info.npz_path,
            "centroids_x",
            np.dtype("float32"),
            length=length,
        )
        y = _array(
            archive,
            info.npz_path,
            "centroids_y",
            np.dtype("float32"),
            length=length,
        )
        probabilities = _array(
            archive,
            info.npz_path,
            "intensities",
            np.dtype("float32"),
            length=length,
        )
        raw_positive = _array(
            archive,
            info.npz_path,
            "is_on",
            np.dtype("uint8"),
            length=length,
        )
        threshold_array = _array(
            archive, info.npz_path, "threshold", np.dtype("float32"), length=1
        )
    finally:
        archive.close()
    _check_scores(info.npz_path, "intensities", probabilities, "invalid_array")
    _check_scores(info.npz_path, "threshold", threshold_array, "invalid_array")
    if info.threshold is not None and not 0 <= info.threshold <= 1:
        _invalid(
            info.npz_path,
            "threshold_mismatch",
            "result index threshold must be finite and in [0, 1]",
            "threshold",
        )
    if not np.all((raw_positive == 0) | (raw_positive == 1)):
        _invalid(
            info.npz_path,
            "invalid_array",
            "is_on values must be 0 or 1",
            "is_on",
        )
    threshold = float(threshold_array[0])
    if info.threshold is not None and not _matches_stored_threshold(
        info.threshold, threshold
    ):
        _invalid(
            info.npz_path,
            "threshold_mismatch",
            "array threshold does not agree with result index",
            "threshold",
        )
    is_positive = raw_positive.astype(bool)
    # NumPy 2 would round a Python float cutoff to the array's float32 dtype.
    cutoff = info.threshold if info.threshold is not None else threshold
    matches = np.array_equal(is_positive, probabilities >= np.float64(cutoff))
    # The original v2 stored-cutoff rule can differ only after rounding down.
    if not matches and cutoff > threshold:
        matches = np.array_equal(is_positive, probabilities >= threshold)
    if not matches:
        _invalid(
            info.npz_path,
            "threshold_mismatch",
            "is_on does not agree with intensities >= threshold",
            "is_on",
        )
    if info.on_count is not None and info.on_count != int(is_positive.sum()):
        _invalid(
            info.npz_path,
            "count_mismatch",
            "onCount does not agree with is_on",
            "is_on",
        )
    if info.off_count is not None and info.off_count != length - int(is_positive.sum()):
        _invalid(
            info.npz_path,
            "count_mismatch",
            "offCount does not agree with is_on",
            "is_on",
        )
    return ClassificationResult(
        info,
        cell_ids,
        np.column_stack((x, y)),
        probabilities,
        is_positive,
        threshold,
    )


def _load_match(storage: Storage, info: MatchResultInfo) -> MatchResult:
    archive = _read_npz(storage, info.npz_path)
    try:
        cell_ids_a = _array(archive, info.npz_path, "cell_ids_a", np.dtype("int32"))
        length = len(cell_ids_a)
        values = {
            name: _array(archive, info.npz_path, name, dtype, length=length)
            for name, dtype in (
                ("cell_ids_b", np.dtype("int32")),
                ("intersection_area", np.dtype("int32")),
                ("area_a", np.dtype("int32")),
                ("area_b", np.dtype("int32")),
                ("overlap_fraction_a", np.dtype("float32")),
                ("overlap_fraction_b", np.dtype("float32")),
                ("overlap_fraction_min", np.dtype("float32")),
                ("iou", np.dtype("float32")),
            )
        }
        centroids = (
            {
                side: np.column_stack(
                    (
                        _array(
                            archive,
                            info.npz_path,
                            f"centroids_x_{side}",
                            np.dtype("float32"),
                            length=length,
                        ),
                        _array(
                            archive,
                            info.npz_path,
                            f"centroids_y_{side}",
                            np.dtype("float32"),
                            length=length,
                        ),
                    )
                )
                for side in ("a", "b")
            }
            if length
            else {
                "a": np.empty((0, 2), dtype=np.float32),
                "b": np.empty((0, 2), dtype=np.float32),
            }
        )
        schema_version = _read_member(archive, info.npz_path, "schema_version")
        algorithm_version = _read_member(archive, info.npz_path, "algorithm_version")
        overlap_threshold = _read_member(archive, info.npz_path, "overlap_threshold")
    finally:
        archive.close()
    if (
        schema_version.shape != ()
        or schema_version.dtype != np.dtype("int32")
        or int(schema_version) != 1
    ):
        _invalid(
            info.npz_path,
            "invalid_array",
            "schema_version must be scalar int32 value 1",
            "schema_version",
        )
    if algorithm_version.shape != () or algorithm_version.dtype.kind != "U":
        _invalid(
            info.npz_path,
            "invalid_array",
            "algorithm_version must be a Unicode scalar",
            "algorithm_version",
        )
    if overlap_threshold.shape != () or overlap_threshold.dtype != np.dtype("float32"):
        _invalid(
            info.npz_path,
            "invalid_array",
            "overlap_threshold must be a float32 scalar",
            "overlap_threshold",
        )
    algorithm = str(algorithm_version)
    threshold = float(overlap_threshold)
    for name in (
        "overlap_fraction_a",
        "overlap_fraction_b",
        "overlap_fraction_min",
        "iou",
    ):
        _check_scores(info.npz_path, name, values[name], "invalid_fraction")
    if np.any(values["overlap_fraction_min"] < threshold):
        _invalid(
            info.npz_path,
            "threshold_mismatch",
            "overlap_fraction_min is below overlap_threshold",
            "overlap_fraction_min",
        )
    if (
        len(np.unique(cell_ids_a)) != length
        or len(np.unique(values["cell_ids_b"])) != length
    ):
        _invalid(
            info.npz_path,
            "duplicate_cell_id",
            "cell IDs must be unique on each match side",
        )
    if algorithm != info.algorithm_version or not np.isclose(
        threshold, info.overlap_threshold
    ):
        _invalid(
            info.npz_path,
            "index_mismatch",
            "algorithm metadata does not agree with match index",
        )
    if info.matched_count is not None and info.matched_count != length:
        _invalid(
            info.npz_path,
            "count_mismatch",
            "matchedCount does not agree with result arrays",
        )
    return MatchResult(
        info,
        cell_ids_a,
        values["cell_ids_b"],
        centroids["a"],
        centroids["b"],
        values["intersection_area"],
        values["area_a"],
        values["area_b"],
        values["overlap_fraction_a"],
        values["overlap_fraction_b"],
        values["overlap_fraction_min"],
        values["iou"],
        algorithm,
        threshold,
    )
