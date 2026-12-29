import pytest
from pydantic import ValidationError

from neuroqp.models import TrainingRun

RUN = {"id": "training-1", "status": "success"}


def test_training_run_without_metrics() -> None:
    run = TrainingRun.model_validate(RUN)
    assert run.training_duration_ms is None
    assert run.final_metrics is None
    assert run.recorded_sample_counts is None
    assert run.histories is None


def test_final_metrics_without_raw_metrics() -> None:
    run = TrainingRun.model_validate(
        {**RUN, "trainingDurationMs": 0, "finalMetrics": {"accuracy": 0}}
    )
    assert run.training_duration_ms == 0
    assert run.final_metrics == {"accuracy": 0}
    assert run.recorded_sample_counts is None


def test_raw_metrics_without_final_metrics() -> None:
    run = TrainingRun.model_validate(
        {
            **RUN,
            "recordedSampleCounts": {"on": 0, "off": 0, "total": 0},
            "histories": {"trainLoss": [0.1]},
        }
    )
    assert run.recorded_sample_counts is not None
    assert run.recorded_sample_counts.total == 0
    assert run.histories == {"trainLoss": (0.1,)}
    assert run.final_metrics is None


@pytest.mark.parametrize(
    "metrics",
    [
        {"finalMetrics": {"accuracy": 1}},
        {"histories": {"trainLoss": []}},
        {"trainingDurationMs": None, "finalMetrics": None},
    ],
)
def test_training_run_rejects_incomplete_or_null_metrics(
    metrics: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        TrainingRun.model_validate({**RUN, **metrics})
