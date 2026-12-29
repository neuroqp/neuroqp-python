import json
from pathlib import Path

from neuroqp import open_export, validate_export
from tests.export_factory import full_export, write_json


def test_partial_slices_keep_assignments_and_positions_independent(
    tmp_path: Path,
) -> None:
    root = full_export(tmp_path)
    assigned = {"_id": "slice-1", "animalId": "animal-1"}
    unassigned = {"_id": "slice-2", "apMm": 0}
    write_json(root / "project/slices.json", [assigned, unassigned])
    write_json(root / "data/slices/slice-1/slice.json", assigned)
    write_json(root / "data/slices/slice-2/slice.json", unassigned)
    write_json(root / "data/slices/slice-2/images.json", [])

    with open_export(root) as export:
        animal = export.animal("animal-1")
        first = export.slice("slice-1")
        second = export.slice("slice-2")
        assert animal.slices == (first,)
        assert first.animal is animal
        assert first.slice_coordinate_mm is first.ap_mm is None
        assert first.registration is not None
        assert first.registration.slice_coordinate_mm == -1.25
        assert second.animal is None
        assert second.animal_id is None
        assert second.slice_coordinate_mm == 0


def test_unpositioned_registration_keeps_landmarks(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    write_json(root / "project/slices.json", [{"_id": "slice-1"}])
    write_json(root / "data/slices/slice-1/slice.json", {"_id": "slice-1"})
    path = root / "registration/slices/slice-1/atlas-registration.json"
    registration = json.loads(path.read_text())
    del registration["apMm"]
    write_json(path, registration)

    with open_export(root) as export:
        result = export.slice("slice-1").registration
        assert result is not None
        assert result.slice_coordinate_mm is None
        assert result.atlas_registration is not None
        assert result.atlas_registration.landmarks[0].image.x == 10


def test_missing_assignment_must_agree_with_slice_summary(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    write_json(
        root / "data/slices/slice-1/slice.json", {"_id": "slice-1", "apMm": -1.25}
    )
    assert "inconsistent_slice" in {
        issue.code for issue in validate_export(root).issues
    }


def test_null_is_not_an_omitted_slice_field(tmp_path: Path) -> None:
    root = full_export(tmp_path)
    write_json(root / "project/slices.json", [{"_id": "slice-1", "animalId": None}])
    write_json(
        root / "data/slices/slice-1/slice.json", {"_id": "slice-1", "apMm": None}
    )
    path = root / "registration/slices/slice-1/atlas-registration.json"
    write_json(path, {"slideId": "slice-1", "pointsV2": [], "apMm": None})

    assert {
        (i.path, i.field)
        for i in validate_export(root).issues
        if i.code == "invalid_field"
    } == {
        ("project/slices.json", "0.animalId"),
        ("data/slices/slice-1/slice.json", "apMm"),
        ("registration/slices/slice-1/atlas-registration.json", "apMm"),
    }
