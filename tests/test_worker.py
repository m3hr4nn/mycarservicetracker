"""Tests for the Cloudflare Worker layer (D1 wrapper, delivery fallbacks,
webhook/workflow sync, cron reminders and the /telegram endpoint)."""

import json
import sqlite3
import sys
import types
import unittest
from datetime import datetime

from car_tracker.schedule import TEHRAN
from car_tracker.storage import open_database

NOW = int(datetime(2026, 12, 30, 12, 0, tzinfo=TEHRAN).timestamp())


def _install_workers_stub():
    module = types.ModuleType("workers")

    class Response:
        def __init__(self, body="", status=200):
            self.body = body
            self.status = status

    class WorkerEntrypoint:
        pass

    async def fetch(*args, **kwargs):  # pragma: no cover - replaced in tests
        raise RuntimeError("fetch is not stubbed")

    module.Response = Response
    module.WorkerEntrypoint = WorkerEntrypoint
    module.fetch = fetch
    sys.modules.setdefault("workers", module)


_install_workers_stub()
import worker  # noqa: E402


class FakeTelegram:
    """Records calls and returns scripted results per method."""

    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}
        self.default = (200, "", 0, {"message_id": 1})

    async def call(self, method, params):
        self.calls.append((method, params))
        response = self.responses.get(method, self.default)
        if callable(response):
            return response(method, params)
        if isinstance(response, list):
            return response.pop(0) if len(response) > 1 else response[0]
        return response

    def methods(self):
        return [method for method, _ in self.calls]


class FakeStatement:
    def __init__(self, binding, sql, params=()):
        self.binding = binding
        self.sql = sql
        self.params = params

    def bind(self, *params):
        return FakeStatement(self.binding, self.sql, params)

    def _execute(self):
        cursor = self.binding.connection.execute(self.sql, self.params)
        return cursor

    async def first(self):
        cursor = self._execute()
        row = cursor.fetchone()
        cursor.fetchall()
        cursor.close()
        return dict(row) if row is not None else None

    async def all(self):
        cursor = self._execute()
        rows = [dict(row) for row in cursor.fetchall()]
        cursor.close()
        return {"results": rows}

    async def run(self):
        cursor = self._execute()
        cursor.close()

    async def raw(self):
        cursor = self._execute()
        rows = [dict(row) for row in cursor.fetchall()]
        cursor.close()
        return rows


class FakeD1Binding:
    """Minimal D1 binding backed by sqlite3 for tests."""

    def __init__(self, connection):
        self.connection = connection

    def withSession(self, *_args):
        return self

    def prepare(self, sql):
        return FakeStatement(self, sql)

    async def batch(self, statements):
        results = []
        for statement in statements:
            results.append(await statement.raw())
        return results


class FakeRequest:
    def __init__(self, url, method="POST", headers=None, body=None):
        self.url = url
        self.method = method
        self.headers = headers or {}
        self._body = body

    async def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    async def json(self):
        return self.payload


class DeliverTests(unittest.IsolatedAsyncioTestCase):
    async def test_primary_success_stops_there(self):
        telegram = FakeTelegram()
        entry = worker_entry("sendWidget", {"a": 1}, worker_entry("sendRichMessage", {"b": 2}))
        status = await worker.deliver(telegram, entry)
        self.assertEqual(status, 200)
        self.assertEqual(telegram.methods(), ["sendWidget"])

    async def test_falls_back_through_chain(self):
        telegram = FakeTelegram({
            "sendWidget": (400, "Bad Request: widget unavailable", 0, None),
            "sendRichMessage": (400, "Bad Request: rich unavailable", 0, None),
        })
        entry = worker_entry(
            "sendWidget", {},
            worker_entry("sendRichMessage", {}, worker_entry("sendMessage", {"text": "hi"})),
        )
        status = await worker.deliver(telegram, entry)
        self.assertEqual(status, 200)
        self.assertEqual(telegram.methods(), ["sendWidget", "sendRichMessage", "sendMessage"])

    async def test_message_not_modified_counts_as_success(self):
        telegram = FakeTelegram({
            "editMessageWidgetData": (400, "Bad Request: message is not modified", 0, None),
        })
        entry = worker_entry("editMessageWidgetData", {}, worker_entry("sendWidget", {}))
        self.assertEqual(await worker.deliver(telegram, entry), 200)
        self.assertEqual(telegram.methods(), ["editMessageWidgetData"])

    async def test_flood_wait_does_not_trigger_fallback(self):
        telegram = FakeTelegram({"sendWidget": (429, "Too Many Requests", 7, None)})
        entry = worker_entry("sendWidget", {}, worker_entry("sendRichMessage", {}))
        self.assertEqual(await worker.deliver(telegram, entry), 429)
        self.assertEqual(telegram.methods(), ["sendWidget"])

    async def test_connection_failure_returns_none(self):
        telegram = FakeTelegram({"sendWidget": (None, "connection failed", 0, None)})
        entry = worker_entry("sendWidget", {})
        self.assertIsNone(await worker.deliver(telegram, entry))


def worker_entry(method, params, fallback=None):
    return {"method": method, "params": params, "fallback": fallback}


class Database:
    def __init__(self, connection):
        self.connection = connection

    async def one(self, sql, params=()):
        cursor = self.connection.execute(sql, params)
        row = cursor.fetchone()
        cursor.fetchall()
        cursor.close()
        return dict(row) if row is not None else None

    async def all(self, sql, params=()):
        cursor = self.connection.execute(sql, params)
        rows = [dict(row) for row in cursor.fetchall()]
        cursor.close()
        return rows

    async def run(self, sql, params=()):
        cursor = self.connection.execute(sql, params)
        cursor.close()


class WorkerFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection = open_database(":memory:")
        self.db = Database(self.connection)

    def tearDown(self):
        self.connection.close()

    def seed_driver_with_reminder(self, chat_id=42, language="fa", due_at=NOW):
        self.connection.execute(
            "INSERT INTO drivers (chat_id, language, draft) VALUES (?, ?, NULL)", (chat_id, language)
        )
        self.connection.execute("INSERT INTO cars (id, chat_id, name) VALUES (1, ?, 'پژو ۲۰۶')", (chat_id,))
        self.connection.execute(
            "INSERT INTO services (id, car_id, kind, category, name, serviced_on, odometer) "
            "VALUES (1, 1, 'oil', 'oil', NULL, '2026-12-30', 120000)"
        )
        self.connection.execute(
            "INSERT INTO reminders (service_id, due_at, retry_at) VALUES (1, ?, ?)", (due_at, due_at)
        )
        self.connection.commit()

    async def test_receive_update_deduplicates_and_skips_repeat(self):
        telegram = FakeTelegram()
        update = {
            "update_id": 10,
            "message": {
                "message_id": 1,
                "from": {"id": 42, "first_name": "A", "language_code": "fa-IR"},
                "chat": {"id": 42, "type": "private"},
                "text": "/start",
            },
        }
        await worker.receive_update(self.db, telegram, update)
        self.assertIn("sendWidget", telegram.methods())
        calls = len(telegram.calls)
        await worker.receive_update(self.db, telegram, update)
        self.assertEqual(len(telegram.calls), calls)  # no duplicate delivery
        count = self.connection.execute("SELECT COUNT(*) FROM telegram_updates").fetchone()[0]
        self.assertEqual(count, 1)

    async def test_send_due_reminders_marks_sent_and_cleans_updates(self):
        self.seed_driver_with_reminder()
        self.connection.execute(
            "INSERT INTO telegram_updates (id, received_at) VALUES (1, ?)", (NOW - 8 * 86400,)
        )
        self.connection.execute(
            "INSERT INTO telegram_updates (id, received_at) VALUES (2, ?)", (NOW - 10,)
        )
        self.connection.commit()
        telegram = FakeTelegram()
        await worker.send_due_reminders(self.db, telegram, NOW)
        self.assertEqual(telegram.methods(), ["sendWidget"])
        method, params = telegram.calls[0]
        self.assertEqual(params["chat_id"], 42)
        self.assertTrue(params["allow_queries"])
        reminder = self.connection.execute("SELECT * FROM reminders").fetchone()
        self.assertEqual(reminder["sent_at"], NOW)
        self.assertIsNone(reminder["failed_at"])
        remaining = [row[0] for row in self.connection.execute("SELECT id FROM telegram_updates")]
        self.assertEqual(remaining, [2])
        # Next cron run does not send the same reminder again.
        telegram.calls.clear()
        await worker.send_due_reminders(self.db, telegram, NOW + 300)
        self.assertEqual(telegram.calls, [])

    async def test_send_due_reminders_marks_blocked_and_skips_done(self):
        self.seed_driver_with_reminder()
        telegram = FakeTelegram({"sendWidget": (403, "Forbidden: bot was blocked by the user", 0, None),
                                 "sendRichMessage": (403, "Forbidden", 0, None),
                                 "sendMessage": (403, "Forbidden", 0, None)})
        await worker.send_due_reminders(self.db, telegram, NOW)
        self.assertEqual(telegram.methods(), ["sendWidget", "sendRichMessage", "sendMessage"])
        reminder = self.connection.execute("SELECT * FROM reminders").fetchone()
        self.assertEqual(reminder["failed_at"], NOW)
        self.assertIsNone(reminder["sent_at"])
        # A reminder marked done is ignored even if it is due.
        self.connection.execute("UPDATE reminders SET failed_at = NULL, done_at = ?", (NOW,))
        self.connection.commit()
        telegram = FakeTelegram()
        await worker.send_due_reminders(self.db, telegram, NOW)
        self.assertEqual(telegram.calls, [])

    async def test_send_due_reminders_retries_after_lease_and_handles_flood(self):
        self.seed_driver_with_reminder()
        telegram = FakeTelegram({
            "sendWidget": (500, "Internal Server Error", 0, None),
            "sendRichMessage": (500, "Internal Server Error", 0, None),
            "sendMessage": (500, "Internal Server Error", 0, None),
        })
        await worker.send_due_reminders(self.db, telegram, NOW)
        reminder = self.connection.execute("SELECT * FROM reminders").fetchone()
        self.assertIsNone(reminder["sent_at"])
        self.assertIsNone(reminder["failed_at"])
        self.assertEqual(reminder["retry_at"], NOW + worker.REMINDER_RETRY_SECONDS)
        # Lease blocks overlapping runs, and the reminder is retried after it expires.
        telegram = FakeTelegram()
        await worker.send_due_reminders(self.db, telegram, NOW + 60)
        self.assertEqual(telegram.calls, [])
        await worker.send_due_reminders(self.db, telegram, NOW + worker.REMINDER_RETRY_SECONDS + 1)
        self.assertEqual(telegram.methods(), ["sendWidget"])

    async def test_maybe_sync_bot_registers_widget_updates_once(self):
        telegram = FakeTelegram()
        await worker.maybe_sync_bot(self.db, telegram, "https://bot.example.workers.dev", "s3cret")
        self.assertEqual(telegram.methods(), ["setWebhook", "setMyCommands", "setMyCommands"])
        webhook = telegram.calls[0][1]
        self.assertEqual(webhook["url"], "https://bot.example.workers.dev/telegram")
        self.assertEqual(webhook["secret_token"], "s3cret")
        self.assertIn("widget_query", webhook["allowed_updates"])
        self.assertIn("callback_query", webhook["allowed_updates"])
        self.assertEqual(webhook["max_connections"], 1)
        commands = telegram.calls[1][1]
        self.assertNotIn("language_code", commands)
        self.assertEqual([c["command"] for c in commands["commands"]][:4], ["start", "menu", "quick", "add"])
        persian = telegram.calls[2][1]
        self.assertEqual(persian["language_code"], "fa")
        self.assertEqual(persian["commands"][0]["description"], "باز کردن داشبورد")
        meta = self.connection.execute("SELECT value FROM meta WHERE key = 'bot_sync'").fetchone()
        self.assertEqual(meta[0], worker.SYNC_REVISION)
        # Already synced: nothing else is called.
        telegram.calls.clear()
        await worker.maybe_sync_bot(self.db, telegram, "https://bot.example.workers.dev", "s3cret")
        self.assertEqual(telegram.calls, [])

    async def test_maybe_sync_bot_keeps_state_on_failure(self):
        telegram = FakeTelegram({"setWebhook": (500, "Internal Server Error", 0, None)})
        await worker.maybe_sync_bot(self.db, telegram, "https://bot.example.workers.dev", "s3cret")
        self.assertEqual(telegram.methods(), ["setWebhook"])
        self.assertIsNone(self.connection.execute("SELECT value FROM meta WHERE key = 'bot_sync'").fetchone())


class FetchEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection = open_database(":memory:")
        self.env = types.SimpleNamespace(
            TELEGRAM_BOT_TOKEN="123456:TESTTOKEN",
            TELEGRAM_WEBHOOK_SECRET="hooksecret",
            DB=FakeD1Binding(self.connection),
        )
        self.entrypoint = worker.Default()
        self.entrypoint.env = self.env
        self.telegram_calls = []
        self.original_fetch = worker.fetch

        async def fake_fetch(url, method="GET", headers=None, body=None):
            payload = json.loads(body or "{}")
            self.telegram_calls.append((url.rsplit("/", 1)[1], payload))
            if url.endswith("/setWebhook") or url.endswith("/setMyCommands"):
                return FakeResponse({"ok": True, "result": True})
            return FakeResponse({"ok": True, "result": {"message_id": len(self.telegram_calls)}})

        worker.fetch = fake_fetch

    def tearDown(self):
        worker.fetch = self.original_fetch
        self.connection.close()

    async def post(self, update, secret="hooksecret"):
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret is not None else {}
        request = FakeRequest("https://mycarservicetracker.example.workers.dev/telegram", "POST", headers, update)
        return await self.entrypoint.fetch(request)

    async def test_rejects_wrong_paths_and_secrets(self):
        response = await self.entrypoint.fetch(FakeRequest("https://x.workers.dev/other", "GET"))
        self.assertEqual((response.status, response.body), (404, "Not found"))
        response = await self.entrypoint.fetch(FakeRequest("https://x.workers.dev/telegram", "GET"))
        self.assertEqual((response.status, response.body), (405, "Method not allowed"))
        response = await self.post({"update_id": 1}, secret="wrong")
        self.assertEqual((response.status, response.body), (403, "Forbidden"))
        response = await self.post({"update_id": 1}, secret=None)
        self.assertEqual(response.status, 403)
        response = await self.post({"nope": True})
        self.assertEqual(response.status, 400)
        response = await self.post(ValueError("bad json"))
        self.assertEqual(response.status, 400)
        self.assertEqual(self.telegram_calls, [])

    async def test_missing_configuration_returns_503(self):
        self.env.TELEGRAM_BOT_TOKEN = ""
        response = await self.post({"update_id": 1})
        self.assertEqual(response.status, 503)

    async def test_valid_update_sends_widget_and_syncs_webhook(self):
        update = {
            "update_id": 101,
            "message": {
                "message_id": 1,
                "from": {"id": 77, "first_name": "Sara", "language_code": "fa-IR"},
                "chat": {"id": 77, "type": "private"},
                "text": "/start",
            },
        }
        response = await self.post(update)
        self.assertEqual((response.status, response.body), (200, "OK"))
        methods = [name for name, _ in self.telegram_calls]
        self.assertEqual(methods[0], "sendWidget")
        widget_payload = self.telegram_calls[0][1]
        self.assertEqual(widget_payload["chat_id"], 77)
        self.assertIn("allow_queries", widget_payload)
        self.assertEqual(widget_payload["reply_markup"], {"remove_keyboard": True})
        state = json.loads(widget_payload["chat_data"])
        self.assertEqual(state["l"], "fa")
        self.assertIn("setWebhook", methods)
        webhook = next(payload for name, payload in self.telegram_calls if name == "setWebhook")
        self.assertEqual(webhook["url"], "https://mycarservicetracker.example.workers.dev/telegram")
        self.assertIn("widget_query", webhook["allowed_updates"])
        driver = self.connection.execute("SELECT * FROM drivers WHERE chat_id = 77").fetchone()
        self.assertEqual(driver["language"], "fa")
        # Replay of the same update_id is ignored.
        self.telegram_calls.clear()
        response = await self.post(update)
        self.assertEqual(response.status, 200)
        self.assertEqual(self.telegram_calls, [])

    async def test_widget_query_update_edits_widget_and_answers(self):
        self.connection.execute("INSERT INTO drivers (chat_id, language, draft) VALUES (77, 'en', NULL)")
        self.connection.commit()
        update = {
            "update_id": 202,
            "widget_query": {
                "id": "555",
                "from": {"id": 77, "first_name": "Sara", "language_code": "en"},
                "chat": {"id": 77, "type": "private"},
                "message_id": 9,
                "chat_instance": "ci",
                "data": "add_car",
            },
        }
        response = await self.post(update)
        self.assertEqual(response.status, 200)
        methods = [name for name, _ in self.telegram_calls]
        self.assertEqual(methods[0], "answerWidgetQuery")
        self.assertEqual(methods[1], "editMessageWidgetData")
        self.assertEqual(methods[2], "sendRichMessage")
        edit = self.telegram_calls[1][1]
        self.assertEqual((edit["chat_id"], edit["message_id"]), (77, 9))
        draft = json.loads(
            self.connection.execute("SELECT draft FROM drivers WHERE chat_id = 77").fetchone()[0]
        )
        self.assertEqual(draft["stage"], "in_car_name")
        self.assertEqual(draft["wm"], 9)


if __name__ == "__main__":
    unittest.main()
