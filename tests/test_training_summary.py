import json
from pathlib import Path

from neuroqp import open_export, validate_export
from tests.export_factory import full_export, write_json

TRAINING = Path("classification/stainings/staining-1/training")


def test_summary_mismatches_are_reported_together(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    path = root / TRAINING / "summary.json"
    summary = json.loads(path.read_text())
    summary["trainingRun"]["id"] = "another-run"
    summary["currentSamples"] = {"on": 0, "off": 17, "total": 17, "sliceCount": 3}
    write_json(path, summary)

    issues = validate_export(root).issues
    assert {issue.path for issue in issues} == {(TRAINING / "summary.json").as_posix()}
    assert {(issue.field, issue.code) for issue in issues} == {
        ("trainingRun.id", "inconsistent_reference"),
        ("currentSamples.on", "count_mismatch"),
        ("currentSamples.off", "count_mismatch"),
        ("currentSamples.total", "count_mismatch"),
        ("currentSamples.sliceCount", "count_mismatch"),
    }


def test_current_samples_can_differ_from_training_history(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    samples = root / TRAINING / "samples.jsonl"
    second = json.loads(samples.read_text())
    second.update(label="off", cellId=3)
    samples.write_text(samples.read_text() + json.dumps(second))
    path = root / TRAINING / "summary.json"
    summary = json.loads(path.read_text())
    summary["currentSamples"].update(off=1, total=2)
    write_json(path, summary)

    with open_export(root) as export:
        assert export.classification is not None
        training = export.classification.for_staining("DAPI").training_summary
        assert training.current_samples.slice_count == 1
        assert training.training_run is not None
        assert training.training_run.recorded_sample_counts is not None
        assert training.training_run.recorded_sample_counts.total == 1


def test_unlinked_classifier_requires_explicit_null_link(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    classifier = root / TRAINING.parent / "classifier.json"
    summary = root / TRAINING / "summary.json"
    manifest = root / "manifest.json"
    data = json.loads(manifest.read_text())
    links = data["linkedTrainingRunIdsByStaining"]
    links["staining-1"] = None
    write_json(manifest, data)
    head = json.loads(classifier.read_text())
    head.update(source="platform_import", trainingRunId=None)
    write_json(classifier, head)
    write_json(summary, {**json.loads(summary.read_text()), "trainingRun": None})
    assert validate_export(root).valid

    del links["staining-1"]
    write_json(manifest, data)
    (issue,) = validate_export(root).issues
    assert issue.field == "linkedTrainingRunIdsByStaining.staining-1"
