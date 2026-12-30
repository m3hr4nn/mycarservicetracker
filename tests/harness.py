"""Test harness: an in-memory Telegram + SQLite simulator for the bot."""

import asyncio
import json
from datetime import datetime

from car_tracker.bot import handle_update
from car_tracker.schedule import TEHRAN
from car_tracker.storage import LocalChatDatabase, open_database

# 2026-12-30 12:00 Tehran time.
NOW = int(datetime(2026, 12, 30, 12, 0, tzinfo=TEHRAN).timestamp())


class Harness:
    def __init__(self, user_id=1001, language_code="fa-IR", now=NOW, db=None):
        self.db = db if db is not None else open_database(":memory:")
        self.wrapper = LocalChatDatabase(self.db)
        self.user_id = user_id
        self.language_code = language_code
        self.now = now
        self.update_id = 0
        self.message_id = 100
        self.widgets = {}
        self.texts = {}
        self.outbox = []
        self.new_outbox = []
        self.answers = []
        self.last_widget = None
        self.last_text = None

    # ------------------------------------------------------------------ simulation

    def _next_update(self):
        self.update_id += 1
        return self.update_id

    def _new_message_id(self):
        self.message_id += 1
        return self.message_id

    def _sender(self):
        return {
            "id": self.user_id,
            "is_bot": False,
            "first_name": "Test",
            "language_code": self.language_code,
        }

    def execute(self, update):
        out = asyncio.run(handle_update(self.wrapper, update, now=self.now))
        self.db.commit()
        self.new_outbox = out
        self.outbox.extend(out)
        self._apply(out)
        return out

    def _apply(self, entries):
        for entry in entries:
            method, params = entry["method"], entry["params"]
            if method == "sendWidget":
                mid = self._new_message_id()
                self.widgets[mid] = {
                    "message_id": mid,
                    "state": json.loads(params["chat_data"]),
                    "caption": params["caption"],
                    "html": params["html"],
                    "allow_queries": params.get("allow_queries"),
                }
                self.last_widget = mid
            elif method == "editMessageWidgetData":
                mid = params["message_id"]
                self.widgets[mid] = {
                    **self.widgets.get(mid, {"message_id": mid}),
                    "state": json.loads(params["chat_data"]),
                }
                self.last_widget = mid
            elif method in ("sendRichMessage", "sendMessage"):
                mid = self._new_message_id()
                self.texts[mid] = {"message_id": mid, "entry": entry}
                self.last_text = mid
            elif method == "editMessageText":
                mid = params["message_id"]
                self.texts[mid] = {"message_id": mid, "entry": entry, "edited": True}
            elif method in ("answerWidgetQuery", "answerCallbackQuery"):
                self.answers.append(params)

    def register_widget(self, params):
        """Register an externally built widget message (e.g. a cron reminder)."""
        mid = self._new_message_id()
        self.widgets[mid] = {
            "message_id": mid,
            "state": json.loads(params["chat_data"]),
            "caption": params["caption"],
            "html": params["html"],
            "allow_queries": params.get("allow_queries"),
        }
        self.last_widget = mid
        return mid

    def register_text(self, entry):
        mid = self._new_message_id()
        self.texts[mid] = {"message_id": mid, "entry": entry}
        self.last_text = mid
        return mid

    # ------------------------------------------------------------------ user actions

    def send(self, text=None, **extra):
        message = {
            "message_id": self._new_message_id(),
            "from": self._sender(),
            "chat": {"id": self.user_id, "type": "private"},
            "date": self.now // 1000,
        }
        if text is not None:
            message["text"] = text
        message.update(extra)
        return self.execute({"update_id": self._next_update(), "message": message})

    def command(self, text):
        return self.send(text)

    def tap(self, data, widget=None):
        mid = widget or self.last_widget
        assert mid in self.widgets, f"no widget message {mid}"
        query = {
            "id": str(90000 + self.update_id + 1),
            "from": self._sender(),
            "chat": {"id": self.user_id, "type": "private"},
            "message_id": mid,
            "chat_instance": "ci",
            "data": data,
        }
        return self.execute({"update_id": self._next_update(), "widget_query": query})

    def press(self, data, text_message=None):
        mid = text_message or self.last_text
        assert mid in self.texts, f"no text message {mid}"
        query = {
            "id": str(80000 + self.update_id + 1),
            "from": self._sender(),
            "message": {"message_id": mid, "chat": {"id": self.user_id, "type": "private"}},
            "chat_instance": "ci",
            "data": data,
        }
        return self.execute({"update_id": self._next_update(), "callback_query": query})

    # ------------------------------------------------------------------ inspection

    def state(self, mid=None):
        return self.widgets[mid or self.last_widget]["state"]

    def last_answer(self, key="widget_query_id"):
        return self.answers[-1]

    def methods(self, outbox=None):
        return [entry["method"] for entry in (outbox if outbox is not None else self.new_outbox)]

    def draft(self):
        row = self.db.execute(
            "SELECT draft FROM drivers WHERE chat_id = ?", (self.user_id,)
        ).fetchone()
        return json.loads(row["draft"]) if row and row["draft"] else {}

    def cars(self):
        return self.db.execute(
            "SELECT * FROM cars WHERE chat_id = ? ORDER BY id", (self.user_id,)
        ).fetchall()

    def services(self):
        return self.db.execute(
            "SELECT s.* FROM services s JOIN cars c ON c.id = s.car_id "
            "WHERE c.chat_id = ? ORDER BY s.id", (self.user_id,)
        ).fetchall()

    def reminders(self):
        return self.db.execute(
            "SELECT r.* FROM reminders r JOIN services s ON s.id = r.service_id "
            "JOIN cars c ON c.id = s.car_id WHERE c.chat_id = ? ORDER BY r.service_id",
            (self.user_id,),
        ).fetchall()

    # ------------------------------------------------------------------ convenience

    def add_car(self, name):
        state = self.state()
        self.tap(find_action(state, "add_car"))
        self.send(name)
        return self.cars()[-1]["id"]


def state_actions(state):
    """Every action reachable from a widget state."""
    actions = []
    for card in state.get("c", []):
        if len(card) > 5 and card[5]:
            actions.append(card[5])
    actions += [button[1] for button in state.get("g", [])]
    actions += [button[1] for button in state.get("a", [])]
    return actions


def all_buttons(state):
    buttons = []
    for card in state.get("c", []):
        if len(card) > 5 and card[5]:
            buttons.append({"kind": "card", "action": card[5], "label": card[1]})
    for button in state.get("g", []):
        buttons.append({"kind": "grid", "action": button[1], "label": button[0]})
    for button in state.get("a", []):
        buttons.append({"kind": "action", "action": button[1], "label": button[0]})
    return buttons


def find_action(state, prefix):
    for action in state_actions(state):
        if action == prefix or action.startswith(prefix):
            return action
    raise AssertionError(f"no action {prefix!r} in {state_actions(state)}")


def find_label(state, text):
    for button in all_buttons(state):
        if button["label"] == text:
            return button["action"]
    raise AssertionError(f"no button labelled {text!r} in {[b['label'] for b in all_buttons(state)]}")


def state_texts(state):
    """All human-readable strings in a widget state (for copy checks)."""
    return json.dumps(state, ensure_ascii=False)
