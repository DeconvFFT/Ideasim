"""Files that have to survive a full disk, a crash and a second run at the same time: the recording of paid replies,
the sealed test's ledger and a backtest's results."""
from __future__ import annotations

import contextlib
import errno
import fcntl
import os
import threading
from pathlib import Path

MIN_FREE = 10 * 2**20  # bytes: room for the longest replies of every call in flight, and for the results after them
NO_ROOM = f"less than {MIN_FREE // 2**20} MB is free"


class InUse(OSError):
    """Another process holds the file."""


def has_room(folder: Path) -> bool:
    """False when the disk says it has less than MIN_FREE left. A disk that does not say (some network drives) and one
    that is full in another way (a quota) count as having room: the write itself then finds out."""
    try:
        fs = os.statvfs(folder)
    except OSError:
        return True
    return fs.f_blocks == 0 or fs.f_bavail * fs.f_frsize >= MIN_FREE


def append(fd: int, data: bytes) -> None:
    """Adds data to the end of an open file and waits until the disk has it. If any of that fails, the file is cut back
    to what it held."""
    end = os.fstat(fd).st_size
    try:
        while data:
            data = data[os.write(fd, data):]
        os.fsync(fd)
    except BaseException:
        os.ftruncate(fd, end)
        raise


def sync_folder(folder: Path) -> None:
    """Waits until the disk has the folder's list of names, so a file made or renamed in it is still there after a power
    cut. Some network drives cannot be asked; an error that says the disk is full or broken is raised."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno in (errno.EIO, errno.ENOSPC, errno.EDQUOT):
            raise
    finally:
        os.close(fd)


class Together:
    """Files that come to be in a folder all together. Each is written under a temporary name first, and only when the
    disk has every one are they given their names. After an error, remove() takes away what write() left."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._made: list[Path] = []

    def write(self, files: dict[str, bytes]) -> None:
        parts = {name: self.folder / f".{name}.part" for name in files}
        for name, data in files.items():
            self._made.append(parts[name])
            with parts[name].open("wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        for name, part in parts.items():
            self._made.append(self.folder / name)
            os.replace(part, self.folder / name)
        sync_folder(self.folder)
        sync_folder(self.folder.parent)

    def remove(self) -> None:
        for path in self._made:
            path.unlink(missing_ok=True)
        if self._made:
            sync_folder(self.folder)


class Held:
    """A file no other process may hold now. `lock` keeps this process to one writer at a time."""

    def __init__(self, path: str):
        self.path = path
        self.users = 0
        self.lock = threading.Lock()
        self.new = not os.path.exists(path)
        self.fd = self._open()
        if self.new:
            try:
                sync_folder(Path(path).parent)
            except BaseException:
                self.close()
                raise

    def _open(self) -> int:
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o666)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                os.close(fd)
                raise InUse(e.errno, "another process holds it", self.path) from e
            except BaseException:
                os.close(fd)
                raise
            if self._names(fd):
                return fd
            os.close(fd)  # the process that held it removed it between the open and the lock

    def _names(self, fd: int) -> bool:
        try:
            return os.path.samestat(os.stat(self.path), os.fstat(fd))
        except FileNotFoundError:
            return False

    def in_place(self) -> bool:
        """Whether the path still names the file that is held: writing to one that was moved away saves nothing."""
        return self._names(self.fd)

    def close(self) -> None:
        with contextlib.suppress(OSError):
            if self.new and os.fstat(self.fd).st_size == 0 and self.in_place():
                os.unlink(self.path)
        os.close(self.fd)


_held: dict[str, Held] = {}
_registry = threading.Lock()


@contextlib.contextmanager
def hold(path: Path):
    """Keeps other processes from holding this file until the block ends, by an error too; the system lets go of it for
    a process that is killed. The process that holds a file may hold it again: the last block to end lets go. Raises
    InUse at once, without waiting, when another process has it. A file this created and nothing was written to is
    removed."""
    name = os.path.realpath(path)
    with _registry:
        held = _held.get(name)
        if held is None:
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            held = _held[name] = Held(name)
        held.users += 1
    try:
        yield held
    finally:
        with _registry:
            held.users -= 1
            if not held.users:
                del _held[name]
                held.close()
