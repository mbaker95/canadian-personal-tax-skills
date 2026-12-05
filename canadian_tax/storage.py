"""Filesystem helpers for single-writer private workspaces."""

import csv
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 1


@contextmanager
def case_lock(value):
    """Serialize CLI processes for one case, including initialization and review."""
    key = hashlib.sha256(os.path.normcase(str(private_path(value))).encode()).hexdigest()
    lock_path = Path(tempfile.gettempdir()) / ("canadian-tax-" + key + ".lock")
    with lock_path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Another command is using this case. Retry after it finishes.") from exc
        # Closing the descriptor releases the OS lock, including after process exit.
        yield


def private_path(value):
    root = Path(value).expanduser().resolve()
    if root == Path(root.anchor) or any(
        (p / ".git").exists() for p in (root, *root.parents)
    ):
        raise ValueError("Choose a dedicated private case directory outside Git.")
    return root


def case_root(value):
    root = private_path(value)
    manifest = read_json(root / "case.json", {})
    if manifest.get("schema_version") != SCHEMA_VERSION or not isinstance(
        manifest.get("years"), list
    ):
        raise ValueError(
            "Expected an initialized case with supported schema version 1."
        )
    return root


def year_dir(root, year):
    if int(year) not in read_json(root / "case.json", {})["years"]:
        raise ValueError(f"Year {year} has not been added to this case.")
    return root / "years" / str(int(year))


def read_json(path, default=None):
    path = Path(path)
    return (
        json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default
    )


@contextmanager
def atomic_file(path, *, binary=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".")
    try:
        with os.fdopen(
            fd,
            "wb" if binary else "w",
            **({} if binary else {"encoding": "utf-8", "newline": ""}),
        ) as out:
            yield out
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path, data):
    with atomic_file(path) as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


def write_csv(path, rows, fields):
    with atomic_file(path) as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def file_digest(path):

    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
