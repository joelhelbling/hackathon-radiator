"""Where artifacts live: metadata in SQLite, the files themselves on disk."""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS artifacts (
    id             TEXT PRIMARY KEY,
    kind           TEXT NOT NULL,      -- 'html' or 'image'
    mime           TEXT NOT NULL,
    ext            TEXT NOT NULL,
    title          TEXT NOT NULL DEFAULT '',
    author         TEXT NOT NULL DEFAULT '',
    token_hash     TEXT NOT NULL,
    ip             TEXT NOT NULL,
    size           INTEGER NOT NULL,
    created_at     REAL NOT NULL,
    first_shown_at REAL,
    shown_count    INTEGER NOT NULL DEFAULT 0
);
"""

PUBLIC_FIELDS = ("id", "kind", "mime", "title", "author", "size", "created_at",
                 "first_shown_at", "shown_count")


def hash_token(token):
    return hashlib.sha256(token.lower().encode()).hexdigest()


class Store:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.files_dir = os.path.join(data_dir, "artifacts")
        os.makedirs(self.files_dir, exist_ok=True)
        self.db_path = os.path.join(data_dir, "radiator.db")
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)
        self.master_token = self._load_master_token()

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _load_master_token(self):
        """The master token deletes anything. Generated once, kept out of the repo."""
        path = os.path.join(self.data_dir, "master-token")
        if not os.path.exists(path):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(secrets.token_hex(16) + "\n")
        with open(path) as f:
            return f.read().strip()

    def path_for(self, artifact):
        return os.path.join(self.files_dir, "%s.%s" % (artifact["id"], artifact["ext"]))

    def add(self, data, kind, mime, ext, token, ip, title="", author="", now=None):
        artifact = {
            "id": secrets.token_hex(4), "kind": kind, "mime": mime, "ext": ext,
            "title": title, "author": author, "token_hash": hash_token(token),
            "ip": ip, "size": len(data), "created_at": time.time() if now is None else now,
            "first_shown_at": None, "shown_count": 0,
        }
        with open(self.path_for(artifact), "wb") as f:
            f.write(data)
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO artifacts (id, kind, mime, ext, title, author, token_hash, ip,"
                " size, created_at) VALUES (:id, :kind, :mime, :ext, :title, :author,"
                " :token_hash, :ip, :size, :created_at)", artifact)
        return artifact

    def get(self, artifact_id):
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        return dict(row) if row else None

    def all(self):
        with closing(self._connect()) as db:
            rows = db.execute("SELECT * FROM artifacts ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def latest_from(self, ip):
        """The most recent artifact still present from this address, if any."""
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM artifacts WHERE ip = ? ORDER BY created_at DESC"
                             " LIMIT 1", (ip,)).fetchone()
        return dict(row) if row else None

    def may_delete(self, artifact, token):
        token = (token or "").lower()
        return (hmac.compare_digest(hash_token(token), artifact["token_hash"])
                or hmac.compare_digest(token, self.master_token))

    def delete(self, artifact):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM artifacts WHERE id = ?", (artifact["id"],))
        try:
            os.remove(self.path_for(artifact))
        except FileNotFoundError:
            pass

    def mark_shown(self, artifact_id, now=None):
        now = time.time() if now is None else now
        with closing(self._connect()) as db, db:
            db.execute("UPDATE artifacts SET shown_count = shown_count + 1,"
                       " first_shown_at = COALESCE(first_shown_at, ?) WHERE id = ?",
                       (now, artifact_id))


def public(artifact):
    """The fields that are safe to show anyone (no token hash, no IP)."""
    return {k: artifact[k] for k in PUBLIC_FIELDS}
