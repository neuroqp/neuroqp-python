"""Publish verified skill updates and recover from failed directory swaps."""

import os
import shutil
import tempfile
from contextlib import suppress
from pathlib import Path


def _entry(path: Path) -> os.stat_result | None:
    # A dangling link still occupies the destination or holds the original.
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _contents(root: Path) -> dict[Path, tuple[int, ...]]:
    """Record staged entries so rollback can leave concurrent edits alone."""
    entries: dict[Path, tuple[int, ...]] = {}
    for path in root.rglob("*"):
        info = path.lstat()
        entries[path.relative_to(root)] = (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )
    return entries


def _publish(source: Path, target: Path) -> None:
    if os.name == "nt":
        # Windows rename refuses an existing destination.
        source.rename(target)
    elif source.is_symlink():
        # A relative symlink can be dangling while in the backup folder.
        target.symlink_to(os.readlink(source))
        source.unlink()
    else:
        # POSIX rename can replace an empty directory. Claim the name
        # exclusively and remove only our own empty reservation on failure.
        target.mkdir(mode=0o700)
        reservation = target.lstat()
        try:
            source.rename(target)
        except BaseException:
            with suppress(OSError):
                if os.path.samestat(reservation, target.lstat()):
                    target.rmdir()
            raise


def _restore(
    target: Path,
    backup: Path,
    staged: os.stat_result,
    entries: dict[Path, tuple[int, ...]],
) -> None:
    current = _entry(target)
    if current is not None:
        if not os.path.samestat(current, staged):
            raise FileExistsError("destination changed")
        # Check the tree after moving it out of the public path. A writer
        # could have edited or replaced it immediately before the rename.
        withdrawn = target.rename(backup.with_name("withdrawn"))
        try:
            if (
                not os.path.samestat(withdrawn.lstat(), staged)
                or _contents(withdrawn) != entries
            ):
                raise FileExistsError("destination changed")
        except OSError:
            try:
                _publish(withdrawn, target)
            except OSError as error:
                raise OSError(f"changed files preserved at {withdrawn}") from error
            raise
        shutil.rmtree(withdrawn, ignore_errors=True)
    _publish(backup, target)


def replace_directories(source: Path, originals: dict[Path, os.stat_result]) -> None:
    """Keep every original until all selected replacements have succeeded."""
    work: dict[Path, Path] = {}
    staged: dict[Path, tuple[os.stat_result, dict[Path, tuple[int, ...]]]] = {}
    try:
        for target in originals:
            folder = Path(tempfile.mkdtemp(prefix=".neuroqp-skill-", dir=target.parent))
            work[target] = folder
            new = shutil.copytree(source, folder / "new")
            staged[target] = new.lstat(), _contents(new)

        for target, original in originals.items():
            current = target.lstat()
            if (
                not os.path.samestat(current, original)
                or current.st_ctime_ns != original.st_ctime_ns
            ):
                raise FileExistsError(f"skill changed during update: {target}")
            backup = work[target] / "old"
            target.rename(backup)
            if not os.path.samestat(backup.lstat(), original):
                raise FileExistsError(f"skill changed during update: {target}")
            _publish(work[target] / "new", target)
    except BaseException as error:
        recovery = []
        for target, folder in reversed(work.items()):
            backup = folder / "old"
            try:
                if target in staged and _entry(backup) is not None:
                    _restore(target, backup, *staged[target])
            except OSError as failure:
                recovery.append(
                    f"Could not restore {target} ({failure}). "
                    f"Once the destination is clear, move {backup} back to {target}."
                )
            # Never delete a backup while handling a failed update.
            shutil.rmtree(folder / "new", ignore_errors=True)
            with suppress(OSError):
                folder.rmdir()
        if recovery:
            raise OSError("\n".join([str(error), *recovery])) from error
        raise

    for folder in work.values():
        shutil.rmtree(folder, ignore_errors=True)
