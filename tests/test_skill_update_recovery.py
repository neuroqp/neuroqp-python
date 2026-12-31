"""Recovery of existing installations after a failed CLI update."""

import hashlib
import importlib.metadata
import json
import shutil
from pathlib import Path

import pytest

from neuroqp import _skill
from neuroqp.cli import main
from tests.test_skill import _archive_with_version, _install_legacy_skill

_UPDATE = ["skill", "update", "--agent", "all"]


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, ...]:
    monkeypatch.chdir(tmp_path)
    targets = _install_legacy_skill(tmp_path, "all")
    for target in targets:
        (target / "note.txt").write_text("original")
    archive = _archive_with_version(tmp_path / "remote", "0.1.2")
    remote = _skill.RemoteSkill(
        "0.1.2",
        "https://python.neuroqp.com/skill/test.zip",
        hashlib.sha256(archive).hexdigest(),
    )
    manifest = _skill.RemoteManifest(None, "", "", {"0.1": remote})
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "0.1.0")
    monkeypatch.setattr(_skill, "_fetch_manifest", lambda *, force: manifest)
    monkeypatch.setattr(_skill, "_download", lambda url: archive)
    return targets


def test_all_updates_a_shared_skills_directory_once(
    installed: tuple[Path, ...],
    capsys: pytest.CaptureFixture[str],
) -> None:
    first, second = installed
    shutil.rmtree(second.parent)
    try:
        second.parent.symlink_to(first.parent, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are unavailable on this runner")

    assert main(_UPDATE) == 0
    output = capsys.readouterr().out
    assert str(first) in output and str(second) in output
    assert json.loads((second / "skill.json").read_bytes())["version"] == "0.1.2"


def test_failed_second_update_restores_both_and_can_retry(
    installed: tuple[Path, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rename = Path.rename

    def locked(source: Path, destination: Path) -> Path:
        if destination == installed[1] and source.name == "new":
            raise PermissionError("publish locked")
        return rename(source, destination)

    with monkeypatch.context() as lock:
        lock.setattr(Path, "rename", locked)
        assert main(_UPDATE) == 1

    for target in installed:
        assert (target / "note.txt").read_text() == "original"

    assert main(_UPDATE) == 0
    for target in installed:
        assert json.loads((target / "skill.json").read_bytes())["version"] == "0.1.2"


def test_failed_restore_reports_a_usable_backup(
    installed: tuple[Path, ...],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    first, second = installed
    rename = Path.rename

    def locked(source: Path, destination: Path) -> Path:
        if destination == second:
            raise PermissionError("destination locked")
        return rename(source, destination)

    with monkeypatch.context() as lock:
        lock.setattr(Path, "rename", locked)
        assert main(_UPDATE) == 1

    assert (first / "note.txt").read_text() == "original"
    (backup,) = second.parent.glob(".neuroqp-skill-*/old")
    error = capsys.readouterr().err
    assert str(backup) in error and str(second) in error
    assert not second.exists()
    backup.rename(second)
    assert (second / "note.txt").read_text() == "original"
    assert main(_UPDATE) == 0


def test_update_leaves_competing_destination_in_place(
    installed: tuple[Path, ...],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    first, second = installed
    rename = Path.rename

    def compete(source: Path, destination: Path) -> Path:
        result = rename(source, destination)
        if source == second:
            second.mkdir()
            (first / "SKILL.md").write_text("concurrent edit")
        return result

    monkeypatch.setattr(Path, "rename", compete)
    assert main(_UPDATE) == 1
    assert not list(second.iterdir())
    assert (first / "SKILL.md").read_text() == "concurrent edit"
    error = capsys.readouterr().err
    for target in installed:
        (backup,) = target.parent.glob(".neuroqp-skill-*/old")
        assert str(backup) in error
        assert (backup / "note.txt").read_text() == "original"
