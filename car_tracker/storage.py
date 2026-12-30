"""SQLite storage for local polling (mirrors the Cloudflare D1 schema)."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS drivers (
    chat_id INTEGER PRIMARY KEY,
    language TEXT NOT NULL CHECK (language IN ('en', 'fa')),
    draft TEXT
);

CREATE TABLE IF NOT EXISTS cars (
    id INTEGER PRIMARY KEY,
    chat_id INTEGER NOT NULL REFERENCES drivers(chat_id),
    name TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cars_by_driver ON cars(chat_id, id);

CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY,
    car_id INTEGER NOT NULL REFERENCES cars(id),
    kind TEXT NOT NULL CHECK (kind IN ('oil', 'coolant', 'other')),
    name TEXT,
    serviced_on TEXT NOT NULL,
    odometer INTEGER,
    notes TEXT,
    category TEXT,
    cost INTEGER
);
CREATE INDEX IF NOT EXISTS services_by_car ON services(car_id, serviced_on DESC, id DESC);

CREATE TABLE IF NOT EXISTS reminders (
    service_id INTEGER PRIMARY KEY REFERENCES services(id),
    due_at INTEGER NOT NULL,
    retry_at INTEGER NOT NULL,
    sent_at INTEGER,
    failed_at INTEGER,
    done_at INTEGER
);
CREATE INDEX IF NOT EXISTS pending_reminders ON reminders(retry_at)
    WHERE sent_at IS NULL AND failed_at IS NULL;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telegram_updates (
    id INTEGER PRIMARY KEY,
    received_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS telegram_updates_by_received_at ON telegram_updates(received_at);

CREATE TABLE IF NOT EXISTS polling (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    next_update INTEGER NOT NULL
);
INSERT OR IGNORE INTO polling (id, next_update) VALUES (1, 0);
"""

# Additive migrations for databases created by earlier versions.
EXTRA_COLUMNS = (
    ("services", "category", "TEXT"),
    ("services", "cost", "INTEGER"),
    ("reminders", "done_at", "INTEGER"),
)


def open_database(path=":memory:"):
    database = sqlite3.connect(path)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA foreign_keys = ON")
    database.executescript(SCHEMA)
    for table, column, column_type in EXTRA_COLUMNS:
        existing = {row["name"] for row in database.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            database.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")
    database.commit()
    return database


class LocalChatDatabase:
    """Async adapter over a sqlite3 connection used by the polling runner."""

    def __init__(self, database):
        self.database = database

    async def one(self, sql, params=()):
        cursor = self.database.execute(sql, params)
        try:
            row = cursor.fetchone()
            # Drain RETURNING rows so INSERT ... RETURNING writes complete.
            cursor.fetchall()
            return row
        finally:
            cursor.close()

    async def all(self, sql, params=()):
        cursor = self.database.execute(sql, params)
        try:
            return cursor.fetchall()
        finally:
            cursor.close()

    async def run(self, sql, params=()):
        cursor = self.database.execute(sql, params)
        cursor.close()

    async def batch(self, statements):
        for sql, params in statements:
            cursor = self.database.execute(sql, params)
            cursor.close()
