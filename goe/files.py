"""Safe file writes: a file is either its old self or the new one, never half of each."""
import os
import tempfile
import time


def retry(fn):
    """Windows refuses to touch a file while another reader has it open for a moment."""
    for _ in range(9):
        try:
            return fn()
        except PermissionError:
            time.sleep(0.05)
    return fn()


def _temp(path, data, mtime=None):
    """Write `data` next to `path` and return the temporary file's name."""
    handle, temp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".goe-tmp",
                                    dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if mtime is not None:
            os.utime(temp, (mtime, mtime))
    except BaseException:
        os.remove(temp)
        raise
    return temp


def _discard(path):
    try:
        os.remove(path)
    except OSError:
        pass


def write_atomic(path, data, mtime=None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temp = _temp(path, data, mtime)
    try:
        retry(lambda: os.replace(temp, path))
    finally:
        _discard(temp)


class RollbackError(OSError):
    pass


def replace_all(writes, check=None):
    """Replace several files as one step: [(path, data, mtime or None)].

    `check` runs after everything is staged and may raise to cancel. If a replace
    fails, the files already replaced get their old contents back.
    """
    originals, temps, done = [], [], []
    try:
        for path, data, mtime in writes:
            try:
                with open(path, "rb") as f:
                    originals.append((f.read(), os.fstat(f.fileno()).st_mtime))
            except FileNotFoundError:
                originals.append(None)
            temps.append(_temp(path, data, mtime))
        if check:
            check()
        for (path, _, _), temp in zip(writes, temps):
            retry(lambda: os.replace(temp, path))
            done.append(path)
    except BaseException:
        broken = []
        for path, original in zip(done, originals):
            try:
                if original is None:
                    os.remove(path)
                else:
                    write_atomic(path, *original)
            except OSError:
                broken.append(os.path.basename(path))
        if broken:
            raise RollbackError("could not restore " + ", ".join(broken))
        raise
    finally:
        for temp in temps:
            _discard(temp)
