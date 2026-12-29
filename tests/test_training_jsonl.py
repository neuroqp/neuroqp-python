import json
from pathlib import Path

from neuroqp import open_export
from tests.export_factory import full_export


def test_training_sample_preserves_unicode_line_breaks(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    path = root / "classification/stainings/staining-1/training/samples.jsonl"
    row = json.loads(path.read_bytes())
    row["sliceName"] = "region\u2028left\u2029section\u0085A"
    path.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")

    with open_export(root) as export:
        assert export.classification is not None
        (sample,) = export.classification.for_staining("DAPI").training_samples
        assert sample.slice_name == row["sliceName"]
