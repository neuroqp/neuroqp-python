"""Recovery from interrupted or competing skill installations."""

import shutil
from pathlib import Path

import pytest

from neuroqp import _skill


def test_failed_second_copy_allows_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_second_copy(source: Path, destination: Path) -> None:
        destination.mkdir()
        shutil.copy2(source / "skill.json", destination)
        if ".claude" in destination.parts:
            raise OSError("copy interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "copytree", fail_second_copy)
        with pytest.raises(_skill.SkillError, match="copy interrupted"):
            _skill.install_skill("all", project_root=tmp_path)

    assert len(_skill.install_skill("all", project_root=tmp_path)) == 2


def test_rollback_preserves_concurrent_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / ".agents/skills/neuroqp-python"
    second = tmp_path / ".claude/skills/neuroqp-python"
    rename = Path.rename

    def interrupt_publish(source: Path, target: Path) -> Path:
        published = rename(source, target)
        if target == second:
            (first / "SKILL.md").write_bytes(b"local edit")
            (first / "notes").touch()
            raise OSError("publish interrupted")
        return published

    monkeypatch.setattr(Path, "rename", interrupt_publish)
    with pytest.raises(_skill.SkillError, match="publish interrupted"):
        _skill.install_skill("all", project_root=tmp_path)

    assert (first / "SKILL.md").read_bytes() == b"local edit"
    assert (first / "notes").exists()
    assert not (first / "skill.json").exists()
    assert not second.exists()


def test_install_from_read_only_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = tmp_path / "package"
    bundle.mkdir()
    (bundle / "SKILL.md").write_bytes(b"instructions")
    monkeypatch.setattr(_skill, "_bundled_skill_root", lambda: bundle)
    bundle.chmod(0o555)
    try:
        (target,) = _skill.install_skill("codex", project_root=tmp_path)
        assert (target / "SKILL.md").read_bytes() == b"instructions"
    finally:
        bundle.chmod(0o755)
