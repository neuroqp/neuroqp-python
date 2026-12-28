"""Cross-check v2 training summaries against the export snapshot."""

from ._storage import Storage
from ._validation import _issue, _parse_model, _read_json
from .models import ExportLimits, TrainingSample, TrainingSummary, ValidationIssue


def _read_training_summary(
    storage: Storage,
    path: object,
    staining_id: str | None,
    linked_runs: dict[str, str | None],
    limits: ExportLimits,
    issues: list[ValidationIssue],
) -> TrainingSummary | None:
    if staining_id is not None and staining_id not in linked_runs:
        issues.append(
            _issue(
                "manifest.json",
                "inconsistent_reference",
                "missing training run link for classified staining",
                f"linkedTrainingRunIdsByStaining.{staining_id}",
            )
        )

    # The classification manifest validator reports missing member paths.
    if not isinstance(path, str) or path not in storage.members:
        return None
    summary = _parse_model(
        TrainingSummary, _read_json(storage, path, limits, issues), path, issues
    )
    if summary is None or staining_id is None:
        return summary
    if summary.staining.id != staining_id:
        issues.append(
            _issue(
                path,
                "inconsistent_reference",
                "staining identity does not agree with classification manifest",
            )
        )
    run = summary.training_run
    run_id = run.id if run is not None else None
    if staining_id in linked_runs and run_id != linked_runs[staining_id]:
        issues.append(
            _issue(
                path,
                "inconsistent_reference",
                "trainingRun does not agree with manifest.json",
                "trainingRun.id" if run is not None else "trainingRun",
            )
        )

    return summary


def _check_current_samples(
    summary: TrainingSummary,
    path: str,
    samples: tuple[TrainingSample, ...],
    issues: list[ValidationIssue],
) -> None:
    counts = summary.current_samples
    on = sum(sample.label == "on" for sample in samples)
    for field, recorded, actual in (
        ("on", counts.on, on),
        ("off", counts.off, len(samples) - on),
        ("total", counts.total, len(samples)),
        ("sliceCount", counts.slice_count, len({s.slice_id for s in samples})),
    ):
        if recorded != actual:
            issues.append(
                _issue(
                    path,
                    "count_mismatch",
                    f"expected {actual} from training samples",
                    f"currentSamples.{field}",
                )
            )
