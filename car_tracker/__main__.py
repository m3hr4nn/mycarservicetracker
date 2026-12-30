import json
import logging
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .bot import handle_update, odometer_text, service_name
from .messages import display_number, tr
from .storage import open_database

LOG = logging.getLogger(__name__)


class TelegramError(Exception):
    def __init__(self, code=None, retry_after=0):
        self.code = code
        self.retry_after = retry_after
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
            raise TelegramError(error.code, retry_after) from None
        except (URLError, OSError, ValueError):
            raise TelegramError() from None
        if not payload["ok"]:
            raise TelegramError(
                payload.get("error_code"), payload.get("parameters", {}).get("retry_after", 0)
            )
        return payload["result"]


def deliver_reminders(database, telegram, now):
    reminders = database.execute(
        """
        SELECT r.service_id, c.chat_id, c.name AS car, u.language, s.kind, s.name,
               s.serviced_on, s.odometer
        FROM reminders r
        JOIN services s ON s.id = r.service_id
        JOIN cars c ON c.id = s.car_id
        JOIN drivers u ON u.chat_id = c.chat_id
        WHERE r.sent_at IS NULL AND r.failed_at IS NULL AND r.retry_at <= ?
        ORDER BY r.retry_at LIMIT 20
        """,
        (now,),
    ).fetchall()

    for reminder in reminders:
        language = reminder["language"]
        text = tr(
            language, "reminder", car=reminder["car"], service=service_name(language, reminder),
            action=tr(language, f"reminder_{reminder['kind']}"),
            date=display_number(language, reminder["serviced_on"]),
        )
        if reminder["odometer"] is not None:
            reading = odometer_text(language, reminder["odometer"])
            text += "\n" + tr(language, "last_odometer", reading=reading)
        try:
            telegram.call("sendMessage", chat_id=reminder["chat_id"], text=text)
        except TelegramError as error:
            LOG.warning("Reminder %s: %s", reminder["service_id"], error)
            with database:
                if error.code == 403:
                    database.execute("UPDATE reminders SET failed_at = ? WHERE service_id = ?",
                                     (now, reminder["service_id"]))
                else:
                    database.execute("UPDATE reminders SET retry_at = ? WHERE service_id = ?",
                                     (now + max(300, error.retry_after), reminder["service_id"]))
            if error.code in (None, 429):
                break
        else:
            with database:
                database.execute("UPDATE reminders SET sent_at = ? WHERE service_id = ?",
                                 (now, reminder["service_id"]))


def run(database, telegram):
    offset = database.execute("SELECT next_update FROM polling").fetchone()[0]
    while True:
        deliver_reminders(database, telegram, int(time.time()))
        try:
            updates = telegram.call(
                "getUpdates", offset=offset, timeout=15, allowed_updates=["message", "callback_query"]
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
            with database:
                outbox = handle_update(database, update)
                database.execute("UPDATE polling SET next_update = ?", (next_offset,))
            offset = next_offset
            for method, params in outbox:
                try:
                    telegram.call(method, **params)
                except TelegramError as error:
                    LOG.warning("%s: %s", method, error)
                    if error.retry_after:
                        time.sleep(error.retry_after)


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
