"""Private built-in chat history, separate from external harness sessions."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import uuid

from .state import prepare_state_directory
from .terminal_text import terminal_text

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGES = 4


def validate_session_id(value):
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError()
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Choose a built-in Qode conversation ID from /resume.") from exc
    return value


def image_extension(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    raise ValueError("Attach a PNG, JPEG, WebP, or GIF image.")


class ChatStore:
    def __init__(self, state_dir):
        self.directory = prepare_state_directory(state_dir) / "basic"
        self.directory.mkdir(mode=0o700, exist_ok=True)
        self.attachments = self.directory / "attachments"
        self.attachments.mkdir(mode=0o700, exist_ok=True)
        self.database = self.directory / "conversations.sqlite3"
        self.connection = sqlite3.connect(self.database, timeout=10)
        self.database.chmod(0o600)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, model TEXT NOT NULL,
                created REAL NOT NULL, updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id),
                role TEXT NOT NULL, content TEXT NOT NULL, images TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'complete', reasoning TEXT NOT NULL DEFAULT '',
                stats TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS session_messages ON messages(session_id, id);
        """)

    def close(self):
        self.connection.close()

    def create(self, model):
        identifier, now = str(uuid.uuid4()), time.time()
        with self.connection:
            self.connection.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
                                    (identifier, "New conversation", model, now, now))
        return identifier

    def list(self, limit=100):
        return [dict(row) for row in self.connection.execute(
            "SELECT * FROM sessions ORDER BY updated DESC LIMIT ?", (limit,))]

    def read(self, identifier):
        validate_session_id(identifier)
        row = self.connection.execute("SELECT * FROM sessions WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError("Built-in Qode conversation not found. External harness histories are separate.")
        result = dict(row)
        result["messages"] = []
        for message in self.connection.execute("SELECT * FROM messages WHERE session_id=? ORDER BY id", (identifier,)):
            item = dict(message)
            item["images"], item["stats"] = json.loads(item["images"]), json.loads(item["stats"])
            result["messages"].append(item)
        return result

    @contextmanager
    def writer(self, identifier):
        """Prevent overlapping turns from two terminals in the same conversation."""
        import fcntl
        validate_session_id(identifier)
        with (self.directory / (identifier + ".lock")).open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("This conversation already has an active response in another terminal.") from exc
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def import_image(self, filename):
        path = Path(filename).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("The image path must identify a file.")
        with path.open("rb") as source:
            data = source.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError("Each image must be at most 10 MiB.")
        name = hashlib.sha256(data).hexdigest() + image_extension(data)
        destination = self.attachments / name
        if not destination.exists():
            try:
                with destination.open("xb") as output:
                    output.write(data)
                destination.chmod(0o600)
            except FileExistsError:
                pass
        return name

    def image_path(self, name):
        if (not isinstance(name, str) or Path(name).name != name
                or len(name) > 70 or not name or any(c not in "0123456789abcdef.pngjwebif" for c in name)):
            raise ValueError("Invalid saved image reference.")
        path = (self.attachments / name).resolve(strict=True)
        if path.parent != self.attachments.resolve() or not path.is_file():
            raise ValueError("Saved image is outside Qode's attachment directory.")
        return path

    def begin_turn(self, identifier, model, text, images):
        self.read(identifier)
        now = time.time()
        with self.connection:
            self.connection.execute("UPDATE messages SET status='interrupted' WHERE session_id=? AND status='pending'", (identifier,))
            self.connection.execute("INSERT INTO messages(session_id,role,content,images,created) VALUES (?, 'user', ?, ?, ?)",
                                    (identifier, text, json.dumps(images), now))
            row = self.connection.execute("INSERT INTO messages(session_id,role,content,status,created) VALUES (?, 'assistant', '', 'pending', ?)",
                                          (identifier, now))
            self.connection.execute("UPDATE sessions SET model=?, updated=?, title=CASE WHEN title='New conversation' THEN ? ELSE title END WHERE id=?",
                                    (model, now, text[:80] or "Image conversation", identifier))
        return row.lastrowid

    def finish_turn(self, message_id, text, reasoning, status, stats=None):
        if status not in {"pending", "complete", "interrupted", "failed", "unknown"}:
            raise ValueError("Invalid conversation outcome.")
        with self.connection:
            self.connection.execute("UPDATE messages SET content=?, reasoning=?, status=?, stats=? WHERE id=?",
                                    (text, reasoning, status, json.dumps(stats or {}), message_id))
            self.connection.execute("UPDATE sessions SET updated=? WHERE id=(SELECT session_id FROM messages WHERE id=?)",
                                    (time.time(), message_id))

    def history(self, identifier):
        return [{"role": m["role"], "content": m["content"],
                 "images": [str(self.image_path(name)) for name in m["images"]]}
                for m in self.read(identifier)["messages"]
                if m["role"] == "user" or m["content"] and m["status"] in {"complete", "interrupted", "unknown", "failed"}]
