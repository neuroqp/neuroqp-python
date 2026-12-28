import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from neuroqp import open_export, validate_export
from tests.export_factory import MINIMAL

IMAGES = "data/slices/slice-1/images"
PREFIX = f"{IMAGES}/image-1__"


def _image_export(tmp_path: Path, original: str, stored: str) -> Path:
    target = tmp_path / "export.zip"
    metadata = MINIMAL / f"{IMAGES}.json"
    (image,) = json.loads(metadata.read_text())
    source = MINIMAL / image["archivePath"]
    image.update(originalFilename=original, archivePath=PREFIX + stored)
    with ZipFile(target, "w") as archive:
        for path in MINIMAL.rglob("*"):
            if path.is_file() and path not in (metadata, source):
                archive.write(path, path.relative_to(MINIMAL).as_posix())
        archive.writestr(f"{IMAGES}.json", json.dumps([image]))
        archive.write(source, image["archivePath"])
    return target


@pytest.mark.parametrize(
    ("original", "stored"),
    [
        ("brain1.czi", "brain1.czi.tif"),
        ("scan/β\\detail", "scan_β_detail.png"),
        ("legacy.czi", "legacy.czi"),
        ("a" * 250 + ".TIFF", "a" * 241 + ".TIFF"),
        ("é" * 120 + "🔬.czi", "é" * 120 + ".tif"),
    ],
)
def test_open_exported_image(tmp_path: Path, original: str, stored: str) -> None:
    with open_export(_image_export(tmp_path, original, stored)) as export:
        (image,) = export.slices[0].find_images(filename=original)
        assert image.metadata.archive_path == PREFIX + stored
        with image.open() as stream:
            assert stream.read() == (MINIMAL / (PREFIX + "minimal.tif")).read_bytes()


@pytest.mark.parametrize(
    ("original", "alias"),
    [
        ("scan.TIFF", "scan.TIFF.tif"),
        ("brain.czi", "brain.czi.TIF"),
        ("brain.czi", "brain.tif"),
        ("a" * 243, "a" * 243 + ".tif"),
        ("a" * 243, "a" * 241 + ".tif"),
    ],
)
def test_reject_image_alias_even_if_present(
    tmp_path: Path, original: str, alias: str
) -> None:
    report = validate_export(_image_export(tmp_path, original, alias))
    assert [issue.code for issue in report.issues] == ["invalid_archive_path"]
