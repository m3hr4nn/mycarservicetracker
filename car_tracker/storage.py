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
    notes TEXT
);
CREATE INDEX IF NOT EXISTS services_by_car ON services(car_id, serviced_on DESC, id DESC);

CREATE TABLE IF NOT EXISTS reminders (
    service_id INTEGER PRIMARY KEY REFERENCES services(id),
    due_at INTEGER NOT NULL,
    retry_at INTEGER NOT NULL,
    sent_at INTEGER,
    failed_at INTEGER
);
CREATE INDEX IF NOT EXISTS pending_reminders ON reminders(retry_at)
    WHERE sent_at IS NULL AND failed_at IS NULL;

CREATE TABLE IF NOT EXISTS polling (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    next_update INTEGER NOT NULL
);
INSERT OR IGNORE INTO polling (id, next_update) VALUES (1, 0);
"""


def open_database(path):
    database = sqlite3.connect(path)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA foreign_keys = ON")
    database.executescript(SCHEMA)
    return database


class LocalChatDatabase:
    def __init__(self, database):
        self.database = database

    async def one(self, sql, params):
        return self.database.execute(sql, params).fetchone()

    async def all(self, sql, params):
        return self.database.execute(sql, params).fetchall()

    def write(self, sql, params):
        self.database.execute(sql, params)
