import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


class Database:
    def __init__(self, path="data/proxsaver.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS frozen(id TEXT PRIMARY KEY, name TEXT, boot REAL);
                CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, body TEXT);
                CREATE TABLE IF NOT EXISTS rules(id TEXT PRIMARY KEY, body TEXT);
                CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts INTEGER, message TEXT);
                CREATE TABLE IF NOT EXISTS wake(id TEXT PRIMARY KEY, due INTEGER, state TEXT);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def rules(self):
        with self.connect() as db:
            return {k: json.loads(v) for k, v in db.execute("SELECT * FROM rules")}

    def save(self, key, rule):
        with self.connect() as db:
            db.execute("REPLACE INTO rules VALUES (?,?)", (key, json.dumps(rule)))
            db.execute("DELETE FROM wake WHERE id=?", (key,))

    def schedule(self, key, due=None, state=None):
        with self.connect() as db:
            db.execute("DELETE FROM wake WHERE id=?", (key,))
            if due:
                db.execute("INSERT INTO wake VALUES (?,?,?)", (key, due, state))

    def wakeups(self):
        with self.connect() as db:
            return {k: (due, state) for k, due, state in db.execute("SELECT * FROM wake")}

    def log(self, message):
        with self.connect() as db:
            db.execute("INSERT INTO events(ts,message) VALUES (?,?)", (int(time.time()), message))
            db.execute("DELETE FROM events WHERE id <= last_insert_rowid()-50000")

    def events(self, before):
        with self.connect() as db:
            return db.execute("SELECT * FROM events WHERE id < ? ORDER BY id DESC LIMIT 200",
                              (before,)).fetchall()

    def task(self, key, value):
        with self.connect() as db:
            if value:
                db.execute("REPLACE INTO tasks VALUES (?,?)", (key, json.dumps(value)))
            else:
                db.execute("DELETE FROM tasks WHERE id=?", (key,))

    def tasks(self):
        with self.connect() as db:
            return {k: json.loads(v) for k, v in db.execute("SELECT * FROM tasks")}

    def frozen(self):
        with self.connect() as db:
            return {k: (name, boot) for k, name, boot in db.execute("SELECT * FROM frozen")}

    def freeze(self, key, name=None, boot=None):
        with self.connect() as db:
            db.execute("DELETE FROM frozen WHERE id=?", (key,))
            if name:
                db.execute("INSERT INTO frozen VALUES (?,?,?)", (key, name, boot))
