import hmac
import json
import logging
import time
from urllib.parse import urlsplit

from workers import Response, WorkerEntrypoint, fetch

from car_tracker.bot import handle_update
from car_tracker.reminders import CLAIM_REMINDER, DUE_REMINDERS, reminder_entries
from car_tracker.schedule import date_of_timestamp

LOG = logging.getLogger(__name__)
UPDATE_RETENTION_SECONDS = 7 * 86400
REMINDER_RETRY_SECONDS = 300
SYNC_REVISION = "glass-dashboard-1"
ALLOWED_UPDATES = ["message", "callback_query", "widget_query"]
COMMANDS = {
    "": [
        {"command": "start", "description": "Open the dashboard"},
        {"command": "menu", "description": "My garage"},
        {"command": "quick", "description": "Quick log a service"},
        {"command": "add", "description": "Log a service"},
        {"command": "cars", "description": "My cars"},
        {"command": "reminders", "description": "Reminders"},
        {"command": "language", "description": "Change language"},
        {"command": "help", "description": "How it works"},
    ],
    "fa": [
        {"command": "start", "description": "باز کردن داشبورد"},
        {"command": "menu", "description": "گاراژ من"},
        {"command": "quick", "description": "ثبت سریع سرویس"},
        {"command": "add", "description": "ثبت سرویس"},
        {"command": "cars", "description": "خودروهای من"},
        {"command": "reminders", "description": "یادآوری‌ها"},
        {"command": "language", "description": "تغییر زبان"},
        {"command": "help", "description": "راهنمای ربات"},
    ],
}


class D1:
    def __init__(self, binding):
        self.database = binding

    def statement(self, sql, params):
        return self.database.prepare(sql).bind(*params)

    async def one(self, sql, params=()):
        return await self.statement(sql, params).first()

    async def all(self, sql, params=()):
        result = await self.statement(sql, params).all()
        return result["results"]

    async def run(self, sql, params=()):
        await self.statement(sql, params).run()

    async def batch(self, statements):
        await self.database.batch([self.statement(sql, params) for sql, params in statements])


class Telegram:
    def __init__(self, token):
        self.token = token

    async def call(self, method, params):
        """Call a Bot API method; returns (status, description, retry_after, result)."""
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        try:
            response = await fetch(
                url,
                method="POST",
                headers={"Content-Type": "application/json"},
                body=json.dumps(params),
            )
            payload = await response.json()
        except Exception:
            # Fetch errors can include the token in the URL.
            return None, "connection failed", 0, None
        if payload.get("ok"):
            return 200, "", 0, payload.get("result")
        return (
            payload.get("error_code", response.status),
            payload.get("description", ""),
            payload.get("parameters", {}).get("retry_after", 0),
            None,
        )


async def deliver(telegram, entry, depth=0):
    """Send one outbox entry, trying its fallback (rich, then plain) on failure."""
    method = entry["method"]
    status, description, _retry_after, result = await telegram.call(method, entry["params"])
    if status == 200:
        return 200
    if status == 400 and "message is not modified" in (description or "").lower():
        return 200
    fallback = entry.get("fallback")
    if fallback and status != 429 and depth < 4:
        return await deliver(telegram, fallback, depth + 1)
    LOG.warning("Telegram %s failed with status %s: %s", method, status, (description or "")[:160])
    return status


async def receive_update(database, telegram, update):
    update_id = update["update_id"]
    receipt = "SELECT id FROM telegram_updates WHERE id = ?"
    if await database.one(receipt, (update_id,)):
        return
    try:
        await database.run(
            "INSERT INTO telegram_updates (id, received_at) VALUES (?, ?)",
            (update_id, int(time.time())),
        )
    except Exception:
        # A concurrent retry can claim the same update first.
        if await database.one(receipt, (update_id,)):
            return
        raise

    outbox = await handle_update(database, update)
    for entry in outbox:
        await deliver(telegram, entry)


async def maybe_sync_bot(database, telegram, origin, secret):
    """One-time-per-revision sync: allow widget queries and publish bot commands."""
    row = await database.one("SELECT value FROM meta WHERE key = 'bot_sync'", ())
    if row is not None and row["value"] == SYNC_REVISION:
        return
    status, description, _retry_after, _result = await telegram.call(
        "setWebhook",
        {
            "url": origin + "/telegram",
            "secret_token": secret,
            "allowed_updates": ALLOWED_UPDATES,
            "max_connections": 1,
        },
    )
    if status != 200:
        LOG.warning("Could not update the webhook: %s %s", status, description)
        return
    for language_code, commands in COMMANDS.items():
        params = {"commands": commands}
        if language_code:
            params["language_code"] = language_code
        await telegram.call("setMyCommands", params)
    await database.run(
        "INSERT INTO meta (key, value) VALUES ('bot_sync', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (SYNC_REVISION,),
    )


async def send_due_reminders(database, telegram, now):
    today = date_of_timestamp(now)
    for reminder in await database.all(DUE_REMINDERS, (now,)):
        service_id = reminder["service_id"]
        # Overlapping cron runs must not deliver the same reminder.
        lease_until = now + REMINDER_RETRY_SECONDS
        claim = await database.one(CLAIM_REMINDER, (lease_until, service_id, now))
        if claim is None:
            continue
        entries = reminder_entries(reminder, today)
        status = await deliver(telegram, entries[0])
        if status == 200:
            await database.run(
                "UPDATE reminders SET sent_at = ? WHERE service_id = ?", (now, service_id)
            )
        elif status == 403:
            await database.run(
                "UPDATE reminders SET failed_at = ? WHERE service_id = ?", (now, service_id)
            )
        else:
            LOG.warning("Reminder %s delivery failed with status %s", service_id, status)
            if status in (None, 429):
                break

    await database.run(
        """
        DELETE FROM telegram_updates WHERE id IN (
            SELECT id FROM telegram_updates WHERE received_at < ? ORDER BY received_at LIMIT 1000
        )
        """,
        (now - UPDATE_RETENTION_SECONDS,),
    )


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        url = urlsplit(request.url)
        if url.path != "/telegram":
            return Response("Not found", status=404)
        if request.method != "POST":
            return Response("Method not allowed", status=405)
        secret = getattr(self.env, "TELEGRAM_WEBHOOK_SECRET", None)
        token = getattr(self.env, "TELEGRAM_BOT_TOKEN", None)
        if not secret or not token:
            return Response("Telegram bot configuration is incomplete", status=503)
        incoming = request.headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
        if not hmac.compare_digest(incoming.encode(), secret.encode()):
            return Response("Forbidden", status=403)
        try:
            update = await request.json()
            if not isinstance(update, dict) or type(update.get("update_id")) is not int:
                return Response("Invalid Telegram update", status=400)
        except (ValueError, TypeError):
            return Response("Invalid JSON", status=400)

        database = D1(self.env.DB.withSession("first-primary"))
        telegram = Telegram(token)
        try:
            await receive_update(database, telegram, update)
        except Exception as error:
            LOG.error("Unable to process Telegram update (%s: %s)", type(error).__name__, error)
            return Response("Update unavailable", status=503)
        try:
            origin = f"{url.scheme}://{url.netloc}"
            await maybe_sync_bot(database, telegram, origin, secret)
        except Exception as error:
            LOG.warning("Bot sync skipped (%s: %s)", type(error).__name__, error)
        return Response("OK")

    async def scheduled(self, controller, env, ctx):
        token = getattr(self.env, "TELEGRAM_BOT_TOKEN", None)
        if not token:
            LOG.warning("Telegram bot token is missing")
            return
        database = D1(self.env.DB.withSession("first-primary"))
        await send_due_reminders(database, Telegram(token), int(time.time()))
