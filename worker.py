import hmac
import json
import logging
import time
from urllib.parse import urlsplit

from js import JSON, Reflect
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint, fetch

from car_tracker.bot import handle_update
from car_tracker.reminders import DUE_REMINDERS, reminder_text

LOG = logging.getLogger(__name__)
UPDATE_RETENTION_SECONDS = 7 * 86400
REMINDER_RETRY_SECONDS = 300


class D1:
    def __init__(self, binding):
        self.database = binding
        self.pending = []

    def statement(self, sql, params):
        prepared = self.database.prepare(sql)
        return Reflect.apply(prepared.bind, prepared, JSON.parse(json.dumps(params)))

    async def one(self, sql, params):
        row = await self.statement(sql, params).first()
        return row.to_py() if row is not None else None

    async def all(self, sql, params):
        result = await self.statement(sql, params).all()
        return result.results.to_py()

    async def run(self, sql, params):
        await self.statement(sql, params).run()

    def write(self, sql, params):
        self.pending.append(self.statement(sql, params))

    async def commit(self):
        await self.database.batch(to_js(self.pending))


class Telegram:
    def __init__(self, token):
        self.token = token

    async def call(self, method, params):
        try:
            response = await fetch(
                f"https://api.telegram.org/bot{self.token}/{method}",
                method="POST",
                headers={"Content-Type": "application/json"},
                body=json.dumps(params),
            )
            payload = await response.json()
        except Exception:
            # Fetch errors can include the token in the URL.
            return None, 0
        if payload.get("ok"):
            return 200, 0
        return payload.get("error_code", response.status), payload.get(
            "parameters", {}
        ).get("retry_after", 0)


async def receive_update(database, telegram, update):
    update_id = update["update_id"]
    receipt = "SELECT id FROM telegram_updates WHERE id = ?"
    if await database.one(receipt, (update_id,)):
        return

    database.write(
        "INSERT INTO telegram_updates (id, received_at) VALUES (?, ?)",
        (update_id, int(time.time())),
    )
    outbox = await handle_update(database, update)
    try:
        await database.commit()
    except Exception:
        # A concurrent retry can commit the same update first.
        if await database.one(receipt, (update_id,)):
            return
        raise

    for method, params in outbox:
        status, _ = await telegram.call(method, params)
        if status != 200:
            LOG.warning("Telegram %s failed with status %s", method, status)


async def send_due_reminders(database, telegram, now):
    for reminder in await database.all(DUE_REMINDERS, (now,)):
        service_id = reminder["service_id"]
        # Overlapping cron runs must not deliver the same reminder.
        lease_until = now + REMINDER_RETRY_SECONDS
        claim = await database.one(
            """
            UPDATE reminders SET retry_at = ?
            WHERE service_id = ? AND retry_at <= ? AND sent_at IS NULL AND failed_at IS NULL
            RETURNING service_id
            """,
            (lease_until, service_id, now),
        )
        if claim is None:
            continue
        status, retry_after = await telegram.call(
            "sendMessage", {"chat_id": reminder["chat_id"], "text": reminder_text(reminder)}
        )
        if status == 200:
            await database.run(
                "UPDATE reminders SET sent_at = ? WHERE service_id = ? AND retry_at = ?",
                (now, service_id, lease_until),
            )
        elif status == 403:
            await database.run(
                "UPDATE reminders SET failed_at = ? WHERE service_id = ? AND retry_at = ?",
                (now, service_id, lease_until),
            )
        else:
            LOG.warning("Reminder %s delivery failed with status %s", service_id, status)
            if retry_after > REMINDER_RETRY_SECONDS:
                await database.run(
                    "UPDATE reminders SET retry_at = ? WHERE service_id = ? AND retry_at = ?",
                    (now + retry_after, service_id, lease_until),
                )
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
        if urlsplit(request.url).path != "/telegram":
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

        try:
            database = D1(self.env.DB.withSession("first-primary"))
            await receive_update(database, Telegram(token), update)
        except Exception:
            LOG.error("Unable to process Telegram update")
            return Response("Update unavailable", status=503)
        return Response("OK")

    async def scheduled(self, controller, env, ctx):
        token = getattr(self.env, "TELEGRAM_BOT_TOKEN", None)
        if not token:
            LOG.warning("Telegram bot token is missing")
            return
        database = D1(self.env.DB.withSession("first-primary"))
        await send_due_reminders(database, Telegram(token), int(time.time()))
