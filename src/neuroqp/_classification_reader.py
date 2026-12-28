"""v2 classification metadata adapter and validator."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ._classification import _ClassificationData, _MatchData
from ._storage import Storage
from ._validation import (
    _check_duplicates,
    _issue,
    _parse_list,
    _parse_model,
    _read_json,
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
    TrainingSummary,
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


def _validate_classification(
    storage: Storage,
    manifest: Manifest,
    slices: tuple[Slice, ...],
    stainings: tuple[Staining, ...],
    limits: ExportLimits,
    issues: list[ValidationIssue],
) -> tuple[tuple[_ClassificationData, ...], tuple[_MatchData, ...]]:
    path = "classification/manifest.json"
    value = _read_json(storage, path, limits, issues)
    if not isinstance(value, dict):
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
        classifier = _parse_model(
            ClassifierMetadata,
            _read_json(storage, paths["classifierPath"], limits, issues),
            paths["classifierPath"],
            issues,
        )
        training = _parse_model(
            TrainingSummary,
            _read_json(storage, paths["trainingSummaryPath"], limits, issues),
            paths["trainingSummaryPath"],
            issues,
        )
        samples = _read_jsonl(
            TrainingSample,
            storage,
            paths["trainingSamplesPath"],
            limits,
            issues,
        )
        index_value = _read_json(storage, paths["resultIndexPath"], limits, issues)
        result_index: tuple[ClassificationResultInfo, ...] | None = None
        index_staining_id: str | None = None
        index_classifier_id: str | None = None
        if isinstance(index_value, dict):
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
                        paths["classifierPath"],
                        "inconsistent_reference",
                        "staining or classifier identity is inconsistent",
                    )
                )
            linked_run = manifest.linked_training_run_ids_by_staining.get(staining_id)
            if linked_run != classifier.training_run_id:
                issues.append(
                    _issue(
                        paths["classifierPath"],
                        "inconsistent_reference",
                        "trainingRunId does not agree with manifest.json",
                        "trainingRunId",
                    )
                )
        if training is not None and training.staining.id != staining_id:
            issues.append(
                _issue(
                    paths["trainingSummaryPath"],
                    "inconsistent_reference",
                    "staining identity does not agree with classification manifest",
                )
            )
        for sample in samples or ():
            if sample.staining_id != staining_id or sample.slice_id not in slice_ids:
                issues.append(
                    _issue(
                        paths["trainingSamplesPath"],
                        "invalid_reference",
                        "training sample references an unknown slice or staining",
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
        for result in result_index or ():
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
        match_value = _read_json(storage, match_path, limits, issues)
        if not isinstance(match_value, dict):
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
        for match_result in match_result_index:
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
