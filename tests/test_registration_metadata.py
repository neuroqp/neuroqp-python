"""Additive v2 fields survive registration coordinate normalization."""

import json
from pathlib import Path

from neuroqp import open_export
from tests.export_factory import full_export, write_json


def test_registration_preserves_extras_without_overriding_coordinates(
    tmp_path: Path,
) -> None:
    root = full_export(tmp_path)
    folder = root / "registration/slices/slice-1"
    path = folder / "atlas-registration.json"
    raw = json.loads(path.read_text())
    metadata = {
        "geometry": {"tilt": {"lrDegrees": 12}},
        "sampledLabels": "section/manifest.json",
        "futureField": None,
    }
    raw.update(metadata, slice_coordinate_mm=99, landmarks=[])
    raw["pointsV2"][0].update(confidence=0.9, image=None)
    write_json(path, raw)

    transform_path = folder / "detail-to-whole-slice.json"
    transform = json.loads(transform_path.read_text())
    transform.update(method="manual", slice_id="other")
    write_json(transform_path, transform)

    with open_export(root) as export:
        registration = export.slices[0].registration
        assert registration is not None
        atlas = registration.atlas_registration
        assert atlas is not None
        assert atlas.model_extra == metadata
        assert atlas.slice_coordinate_mm == -1.25
        assert atlas.landmarks[0].model_extra == {"confidence": 0.9}
        assert atlas.landmarks[0].image.x == 10
        detail = registration.detail_transform
        assert detail is not None
        assert detail.model_extra == {"method": "manual"}
        assert detail.slice_id == "slice-1"
