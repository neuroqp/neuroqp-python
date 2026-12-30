"""Canonical image member names in v2 exports."""

import re

from .models import Image

_MAX_FILENAME_BYTES = 255


def _extension(name: str) -> str:
    match = re.search(r"\.[a-zA-Z0-9]+\Z", name)
    return match[0] if match else ""


def _format(extension: str) -> str:
    lower = extension.lower()
    return ".tif" if lower == ".tiff" else lower


def _valid_image_path(image: Image, slice_path: str) -> bool:
    directory, _, filename = image.archive_path.rpartition("/")
    if directory != f"{slice_path}/images":
        return False

    prefix = f"{image.id}__"
    name = image.original_filename.replace("/", "_").replace("\\", "_")
    if filename == prefix + name:
        return True  # Earlier v2 exports kept the entire sanitized upload name.

    # The stored object's URL is absent from images.json. Infer only its extension
    # and reconstruct the entire filename, including the exporter's byte limit.
    stored = _extension(filename)
    if not stored:
        return False
    original = _extension(name)
    if _format(original) == _format(stored):
        stem, extension = name.removesuffix(original), original
    else:
        stem, extension = name, stored.lower()

    try:
        budget = _MAX_FILENAME_BYTES - len((prefix + extension).encode())
        if budget < 0:
            return False
        # The only incomplete code point can be at the cut.
        kept = stem.encode()[:budget].decode(errors="ignore")
    except UnicodeEncodeError:
        return False
    return filename == prefix + kept + extension
