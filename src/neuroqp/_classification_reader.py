"""v2 classification metadata adapter and validator."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ._classification import _ClassificationData, _MatchData
from ._storage import Storage
from ._training import _check_current_samples, _read_training_summary
from ._validation import (
    _check_duplicates,
    _issue,
    _parse_list,
    _parse_model,
    _read_json,
    _read_json_object,
    _read_jsonl,
)
from .models import (
    ClassificationResultInfo,
    ClassifierMetadata,
    EntityReference,
    ExportLimits,
    Manifest,
    MatchResultInfo,
    Record,
    Slice,
    SliceExclusion,
    Staining,
    TrainingSample,
    ValidationIssue,
)


class _MatchIdentity(BaseModel):
    pair_key: str = Field(alias="pairKey")
    staining_a: EntityReference = Field(alias="stainingA")
    staining_b: EntityReference = Field(alias="stainingB")


def _required_list[T: Record](
    model: type[T],
    value: Any,
    path: str,
    field: str,
    issues: list[ValidationIssue],
) -> tuple[T, ...]:
    if not isinstance(value, list):
        issues.append(_issue(path, "invalid_field", f"{field} must be an array", field))
        return ()
    return _parse_list(model, value, path, issues, prefix=f"{field}.") or ()


def _reference_id(
    value: Any,
    path: str,
    field: str,
    issues: list[ValidationIssue],
) -> str | None:
    if not isinstance(value, dict):
        issues.append(
            _issue(path, "invalid_field", f"{field} must be an object", field)
        )
        return None
    reference = _parse_model(EntityReference, value, path, issues, prefix=f"{field}.")
    return reference.id if reference is not None else None


def _matches_npz_path(path: str, prefix: str, slice_id: str) -> bool:
    # Avoid copying a potentially large index prefix for each slice.
    return path.startswith(prefix) and path[len(prefix) :] == f"{slice_id}.npz"


def _validate_classification(
    storage: Storage,
    manifest: Manifest,
    slices: tuple[Slice, ...],
    stainings: tuple[Staining, ...],
    limits: ExportLimits,
    issues: list[ValidationIssue],
) -> tuple[tuple[_ClassificationData, ...], tuple[_MatchData, ...]]:
    path = "classification/manifest.json"
    value = _read_json_object(storage, path, limits, issues)
    if value is None:
        return (), ()
    if value.get("exportVersion") != "v2":
        issues.append(_issue(path, "unsupported_version", "exportVersion must be v2"))
    staining_entries = value.get("stainings")
    match_entries = value.get("matches")
    if not isinstance(staining_entries, list):
        issues.append(
            _issue(path, "invalid_field", "stainings must be an array", "stainings")
        )
        staining_entries = []
    if not isinstance(match_entries, list):
        issues.append(
            _issue(path, "invalid_field", "matches must be an array", "matches")
        )
        match_entries = []
    linked_runs = manifest.linked_training_run_ids_by_staining
    staining_ids = {item.id for item in stainings}
    slice_ids = {item.id for item in slices}
    selected = manifest.selected_classifier_head_ids_by_staining
    missing_selections = set(selected)
    classifications: list[_ClassificationData] = []
    for index, entry in enumerate(staining_entries):
        prefix = f"stainings.{index}"
        if not isinstance(entry, dict):
            issues.append(
                _issue(path, "invalid_field", "entry must be an object", prefix)
            )
            continue
        staining_id = _reference_id(
            entry.get("staining"), path, f"{prefix}.staining", issues
        )
        summary_path = entry.get("trainingSummaryPath")
        training = _read_training_summary(
            storage,
            summary_path,
            staining_id,
            linked_runs,
            limits,
            issues,
        )
        samples_path = entry.get("trainingSamplesPath")
        samples = None
        sample_issue_start = len(issues)
        if isinstance(samples_path, str) and samples_path in storage.members:
            samples = _read_jsonl(TrainingSample, storage, samples_path, limits, issues)
        if samples is not None and staining_id is not None and samples_path is not None:
            for sample in samples:
                if (
                    sample.staining_id != staining_id
                    or sample.slice_id not in slice_ids
                ):
                    issues.append(
                        _issue(
                            samples_path,
                            "invalid_reference",
                            "training sample references an unknown slice or staining",
                        )
                    )
            # JSONL parsing retains good rows even when other rows are invalid.
            if (
                training is not None
                and summary_path is not None
                and len(issues) == sample_issue_start
            ):
                _check_current_samples(training, summary_path, samples, issues)
        manifest_classifier_id = _reference_id(
            entry.get("classifier"), path, f"{prefix}.classifier", issues
        )
        if staining_id is not None:
            missing_selections.discard(staining_id)
            if (
                manifest_classifier_id is not None
                and selected.get(staining_id) != manifest_classifier_id
            ):
                issues.append(
                    _issue(
                        path,
                        "inconsistent_reference",
                        "classifier does not agree with manifest.json",
                        f"{prefix}.classifier",
                    )
                )
        paths: dict[str, str] = {}
        for field in (
            "classifierPath",
            "trainingSummaryPath",
            "trainingSamplesPath",
            "resultIndexPath",
        ):
            member = entry.get(field)
            if not isinstance(member, str) or member not in storage.members:
                issues.append(
                    _issue(
                        path,
                        "invalid_reference",
                        f"{field} must name an existing member",
                        f"{prefix}.{field}",
                    )
                )
            else:
                paths[field] = member
        omitted = _required_list(
            SliceExclusion,
            entry.get("exclusions"),
            path,
            f"{prefix}.exclusions",
            issues,
        )
        if len(paths) != 4:
            continue
        if staining_id is not None and staining_id not in staining_ids:
            issues.append(
                _issue(path, "unknown_staining", f"unknown staining {staining_id}")
            )
        classifier_path = paths["classifierPath"]
        classifier = _parse_model(
            ClassifierMetadata,
            _read_json(storage, classifier_path, limits, issues),
            classifier_path,
            issues,
        )
        index_value = _read_json_object(
            storage, paths["resultIndexPath"], limits, issues
        )
        result_index: tuple[ClassificationResultInfo, ...] | None = None
        index_staining_id: str | None = None
        index_classifier_id: str | None = None
        if index_value is not None:
            index_staining_id = _reference_id(
                index_value.get("staining"),
                paths["resultIndexPath"],
                "staining",
                issues,
            )
            index_classifier_id = _reference_id(
                index_value.get("classifier"),
                paths["resultIndexPath"],
                "classifier",
                issues,
            )
            result_index = _required_list(
                ClassificationResultInfo,
                index_value.get("slices"),
                paths["resultIndexPath"],
                "slices",
                issues,
            )
        if staining_id is None or manifest_classifier_id is None:
            continue
        if classifier is not None:
            if (
                classifier.staining.id != staining_id
                or result_index is None
                or index_staining_id not in (None, staining_id)
                or index_classifier_id not in (None, classifier.id)
                or manifest_classifier_id != classifier.id
            ):
                issues.append(
                    _issue(
                        classifier_path,
                        "inconsistent_reference",
                        "staining or classifier identity is inconsistent",
                    )
                )
            if (
                staining_id in linked_runs
                and linked_runs[staining_id] != classifier.training_run_id
            ):
                issues.append(
                    _issue(
                        classifier_path,
                        "inconsistent_reference",
                        "trainingRunId does not agree with manifest.json",
                        "trainingRunId",
                    )
                )
        for exclusion in omitted:
            if exclusion.slice_id not in slice_ids:
                issues.append(
                    _issue(
                        path,
                        "invalid_reference",
                        "exclusion references an unknown slice",
                        f"{prefix}.exclusions",
                    )
                )
        result_slice_ids: list[str] = []
        result_prefix = f"classification/stainings/{staining_id}/results/slices/"
        for row, result in enumerate(result_index or ()):
            result_slice_ids.append(result.slice_id)
            if (
                result.slice_id not in slice_ids
                or result.staining_id != staining_id
                or classifier is None
                or result.classifier_id != classifier.id
            ):
                issues.append(
                    _issue(
                        paths["resultIndexPath"],
                        "invalid_reference",
                        "result references an unknown or inconsistent object",
                    )
                )
            if result.npz_path not in storage.members:
                issues.append(
                    _issue(
                        paths["resultIndexPath"],
                        "invalid_reference",
                        "npzPath must name an existing member",
                        "npzPath",
                    )
                )
            elif not _matches_npz_path(result.npz_path, result_prefix, result.slice_id):
                issues.append(
                    _issue(
                        paths["resultIndexPath"],
                        "invalid_reference",
                        "npzPath must match the stainingId and sliceId",
                        f"slices.{row}.npzPath",
                    )
                )
        _check_duplicates(
            paths["resultIndexPath"],
            "slice result",
            result_slice_ids,
            issues,
            code="duplicate_result",
        )
        if (
            classifier is not None
            and training is not None
            and samples is not None
            and result_index is not None
        ):
            classifications.append(
                _ClassificationData(
                    staining_id,
                    classifier,
                    training,
                    samples,
                    result_index,
                    omitted,
                )
            )
    for staining_id in sorted(missing_selections):
        issues.append(
            _issue(
                path,
                "inconsistent_reference",
                f"missing selected classifier for staining {staining_id}",
                "stainings",
            )
        )
    matches: list[_MatchData] = []
    for index, entry in enumerate(match_entries):
        prefix = f"matches.{index}"
        if not isinstance(entry, dict):
            issues.append(
                _issue(path, "invalid_field", "entry must be an object", prefix)
            )
            continue
        manifest_match = _parse_model(
            _MatchIdentity, entry, path, issues, prefix=f"{prefix}."
        )
        _required_list(
            SliceExclusion,
            entry.get("exclusions"),
            path,
            f"{prefix}.exclusions",
            issues,
        )
        match_path = entry.get("matchPath")
        if not isinstance(match_path, str) or match_path not in storage.members:
            issues.append(
                _issue(
                    path,
                    "invalid_reference",
                    "matchPath must name an existing member",
                    f"{prefix}.matchPath",
                )
            )
            continue
        match_value = _read_json_object(storage, match_path, limits, issues)
        if match_value is None:
            continue
        match = _parse_model(_MatchIdentity, match_value, match_path, issues)
        omitted = _required_list(
            SliceExclusion,
            match_value.get("exclusions"),
            match_path,
            "exclusions",
            issues,
        )
        match_result_index = _required_list(
            MatchResultInfo, match_value.get("slices"), match_path, "slices", issues
        )
        if match is None:
            continue
        pair_key = match.pair_key
        staining_a = match.staining_a.id
        staining_b = match.staining_b.id
        if manifest_match is not None and manifest_match.pair_key != pair_key:
            issues.append(
                _issue(
                    match_path,
                    "inconsistent_reference",
                    "pairKey does not agree with classification manifest",
                )
            )
        if manifest_match is not None and (
            manifest_match.staining_a.id,
            manifest_match.staining_b.id,
        ) != (
            staining_a,
            staining_b,
        ):
            issues.append(
                _issue(
                    match_path,
                    "inconsistent_reference",
                    "staining identities do not agree with classification manifest",
                )
            )
        if staining_a not in staining_ids or staining_b not in staining_ids:
            issues.append(
                _issue(
                    match_path,
                    "unknown_staining",
                    "match references an unknown staining",
                )
            )
        for exclusion in omitted:
            if exclusion.slice_id not in slice_ids:
                issues.append(
                    _issue(
                        match_path,
                        "invalid_reference",
                        "exclusion references an unknown slice",
                        "exclusions",
                    )
                )
        result_slice_ids = []
        match_prefix = f"classification/matches/{pair_key}/slices/"
        for row, match_result in enumerate(match_result_index):
            result_slice_ids.append(match_result.slice_id)
            if (
                match_result.slice_id not in slice_ids
                or {
                    match_result.side_a.staining.id,
                    match_result.side_b.staining.id,
                }
                != {staining_a, staining_b}
                or match_result.npz_path not in storage.members
            ):
                issues.append(
                    _issue(
                        match_path,
                        "invalid_reference",
                        "match result references an unknown or inconsistent object",
                    )
                )
            elif not _matches_npz_path(
                match_result.npz_path, match_prefix, match_result.slice_id
            ):
                issues.append(
                    _issue(
                        match_path,
                        "invalid_reference",
                        "npzPath must match the pairKey and sliceId",
                        f"slices.{row}.npzPath",
                    )
                )
        _check_duplicates(
            match_path,
            "slice result",
            result_slice_ids,
            issues,
            code="duplicate_result",
        )
        matches.append(
            _MatchData(
                pair_key,
                staining_a,
                staining_b,
                match_result_index,
                omitted,
            )
        )
    _check_duplicates(
        path,
        "classification staining",
        [item.staining_id for item in classifications],
        issues,
        code="duplicate_result",
    )
    _check_duplicates(
        path,
        "pairKey",
        [item.pair_key for item in matches],
        issues,
        code="duplicate_result",
    )
    return tuple(classifications), tuple(matches)
