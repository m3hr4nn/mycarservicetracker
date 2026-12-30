-- Extended tracker data (service categories, cost, completed reminders)
-- and a small key/value table used to sync bot settings once per release.
ALTER TABLE services ADD COLUMN category TEXT;
ALTER TABLE services ADD COLUMN cost INTEGER;
ALTER TABLE reminders ADD COLUMN done_at INTEGER;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
