import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .bot import handle_update
from .reminders import CLAIM_REMINDER, DUE_REMINDERS, reminder_entries
from .schedule import date_of_timestamp
from .storage import LocalChatDatabase, open_database

LOG = logging.getLogger(__name__)
REMINDER_RETRY_SECONDS = 300
ALLOWED_UPDATES = ["message", "callback_query", "widget_query"]


class TelegramError(Exception):
    def __init__(self, code=None, retry_after=0, description=""):
        self.code = code
        self.retry_after = retry_after
        self.description = description
        super().__init__(f"Telegram API error ({code or 'connection failure'})")


class Telegram:
    def __init__(self, token):
        self.url = f"https://api.telegram.org/bot{token}/"

    def call(self, method, **params):
        request = Request(self.url + method, json.dumps(params).encode(), {
            "Content-Type": "application/json",
        })
        try:
            with urlopen(request, timeout=params.get("timeout", 0) + 10) as response:
                payload = json.load(response)
        except HTTPError as error:
            with error:
                try:
                    details = json.load(error)
                except (ValueError, OSError):
                    details = {}
            retry_after = details.get("parameters", {}).get("retry_after", 0)
            raise TelegramError(error.code, retry_after, details.get("description", "")) from None
        except (URLError, OSError, ValueError):
            raise TelegramError() from None
        if not payload["ok"]:
            raise TelegramError(
                payload.get("error_code"),
                payload.get("parameters", {}).get("retry_after", 0),
                payload.get("description", ""),
            )
        return payload.get("result")


def deliver(telegram, entry, depth=0):
    """Send one outbox entry; fall back to rich text, then plain text."""
    try:
        telegram.call(entry["method"], **entry["params"])
        return 200
    except TelegramError as error:
        if error.code == 400 and "message is not modified" in (error.description or "").lower():
            return 200
        fallback = entry.get("fallback")
        if fallback and error.code != 429 and depth < 4:
            return deliver(telegram, fallback, depth + 1)
        LOG.warning("%s failed: %s", entry["method"], error)
        return error.code


def deliver_reminders(database, telegram, now):
    today = date_of_timestamp(now)
    rows = database.execute(DUE_REMINDERS, (now,)).fetchall()
    for row in rows:
        service_id = row["service_id"]
        lease_until = now + REMINDER_RETRY_SECONDS
        with database:
            claim = database.execute(CLAIM_REMINDER, (lease_until, service_id, now)).fetchone()
        if claim is None:
            continue
        status = deliver(telegram, reminder_entries(row, today)[0])
        with database:
            if status == 200:
                database.execute(
                    "UPDATE reminders SET sent_at = ? WHERE service_id = ?", (now, service_id)
                )
            elif status == 403:
                database.execute(
                    "UPDATE reminders SET failed_at = ? WHERE service_id = ?", (now, service_id)
                )
        if status in (None, 429):
            break


def run(database, telegram):
    offset = database.execute("SELECT next_update FROM polling").fetchone()[0]
    while True:
        deliver_reminders(database, telegram, int(time.time()))
        try:
            updates = telegram.call(
                "getUpdates",
                offset=offset,
                timeout=15,
                allowed_updates=ALLOWED_UPDATES,
            )
        except TelegramError as error:
            if error.code in (401, 404, 409):
                raise SystemExit(
                    f"{error}. Check the token and use one polling instance with webhooks disabled."
                ) from None
            LOG.warning("Polling: %s", error)
            time.sleep(max(5, error.retry_after))
            continue
        for update in updates:
            next_offset = update["update_id"] + 1
            if next_offset <= offset:
                continue
            try:
                with database:
                    outbox = asyncio.run(handle_update(LocalChatDatabase(database), update))
                    database.execute("UPDATE polling SET next_update = ?", (next_offset,))
            except Exception:
                LOG.exception("Failed to handle update %s", update.get("update_id"))
                continue
            offset = next_offset
            for entry in outbox:
                status = deliver(telegram, entry)
                if status == 429:
                    time.sleep(2)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Set TELEGRAM_BOT_TOKEN to the token from BotFather.")
    path = Path(os.environ.get("CAR_TRACKER_DB", "data/tracker.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    database = open_database(path)
    try:
        run(database, Telegram(token))
    except KeyboardInterrupt:
        pass
    finally:
        database.close()


if __name__ == "__main__":
    main()
