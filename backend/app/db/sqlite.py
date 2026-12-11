"""SQLite transaction scopes for application writes and isolated AI reads."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def connect(path: Path, *, readonly: bool = False):
    target = path.resolve().as_uri() + "?mode=ro" if readonly else path
    db = sqlite3.connect(target, uri=readonly, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if readonly:
            db.execute("PRAGMA query_only=ON")
        with db:
            yield db
    finally:
        db.close()
