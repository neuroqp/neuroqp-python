"""Cross-check v2 training summaries against the export snapshot."""

from ._validation import _issue
from .models import TrainingSample, TrainingSummary, ValidationIssue


def _validate_training_summary(
    summary: TrainingSummary,
    path: str,
    staining_id: str,
    linked_runs: dict[str, str | None],
    samples: tuple[TrainingSample, ...] | None,
    issues: list[ValidationIssue],
) -> None:
    if summary.staining.id != staining_id:
        issues.append(
            _issue(
                path,
                "inconsistent_reference",
                "staining identity does not agree with classification manifest",
            )
        )
    run = summary.training_run
    if staining_id not in linked_runs:
        issues.append(
            _issue(
                "manifest.json",
                "inconsistent_reference",
                "missing training run link for classified staining",
                f"linkedTrainingRunIdsByStaining.{staining_id}",
            )
        )
    elif (run.id if run is not None else None) != linked_runs[staining_id]:
        issues.append(
            _issue(
                path,
                "inconsistent_reference",
                "trainingRun does not agree with manifest.json",
                "trainingRun.id" if run is not None else "trainingRun",
            )
        )

    if samples is None:
        return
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
