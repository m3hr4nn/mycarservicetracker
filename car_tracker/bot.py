import json
import re
from datetime import date, datetime
from uuid import uuid4

from .messages import DIGITS, display_number, tr
from .schedule import DEFAULT_MONTHS, TEHRAN, reminder_date, reminder_timestamp

PAGE_SIZE = 4
SERVICE_KINDS = ("oil", "coolant", "other")


def reply_keyboard(rows):
    return {"keyboard": rows, "resize_keyboard": True}


def inline_keyboard(rows):
    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": data} for label, data in row] for row in rows
        ]
    }


def service_name(language, service):
    return service["name"] or tr(language, service["kind"])


def odometer_text(language, odometer):
    return tr(language, "km", odometer=display_number(language, odometer))


class Chat:
    def __init__(self, database, chat_id, language_hint):
        self.database = database
        self.id = chat_id
        self.outbox = []
        driver = database.execute("SELECT * FROM drivers WHERE chat_id = ?", (chat_id,)).fetchone()
        self.is_new = driver is None
        if self.is_new:
            self.language = "fa" if language_hint.split("-")[0] == "fa" else "en"
            database.execute("INSERT INTO drivers VALUES (?, ?, NULL)", (chat_id, self.language))
            self.draft = {}
        else:
            self.language = driver["language"]
            self.draft = json.loads(driver["draft"]) if driver["draft"] else {}

    def text(self, key, **values):
        return tr(self.language, key, **values)

    def number(self, value):
        return display_number(self.language, value)

    def send(self, message, keyboard=None):
        params = {"chat_id": self.id, "text": message}
        if keyboard:
            params["reply_markup"] = keyboard
        self.outbox.append(("sendMessage", params))

    def set_draft(self, step=None, **values):
        self.draft = {"step": step, **values} if step else {}
        self.database.execute(
            "UPDATE drivers SET draft = ? WHERE chat_id = ?",
            (json.dumps(self.draft) if self.draft else None, self.id),
        )

    def prompt(self, key, options=()):
        keyboard = [[*options]] if options else []
        keyboard.append([self.text("cancel")])
        self.send(self.text(key), reply_keyboard(keyboard))

    def menu(self, message=None):
        self.set_draft()
        self.send(message or self.text("welcome"), reply_keyboard([
            [self.text("register"), self.text("log")],
            [self.text("history"), self.text("language")],
        ]))

    def choose_car(self, purpose):
        cars = self.database.execute(
            "SELECT id, name FROM cars WHERE chat_id = ? ORDER BY id", (self.id,)
        ).fetchall()
        if not cars:
            self.menu(self.text("no_cars"))
            return
        self.set_draft("choose_car", purpose=purpose)
        for start in range(0, len(cars), 20):
            group = cars[start:start + 20]
            rows = [f"{self.number(car['id'])}. {car['name']}" for car in group]
            self.send("\n".join(rows))
        options = [self.number(car["id"]) for car in cars] if len(cars) <= 6 else []
        self.prompt("choose_car", options)

    def car(self, car_id):
        return self.database.execute(
            "SELECT * FROM cars WHERE id = ? AND chat_id = ?", (car_id, self.id)
        ).fetchone()

    def history(self, car, page=0):
        services = self.database.execute(
            """
            SELECT * FROM services WHERE car_id = ?
            ORDER BY serviced_on DESC, id DESC LIMIT ? OFFSET ?
            """,
            (car["id"], PAGE_SIZE + 1, page * PAGE_SIZE),
        ).fetchall()
        if not services:
            self.send(self.text("empty_history", car=car["name"]))
            return
        lines = [self.text("history_title", car=car["name"])]
        for service in services[:PAGE_SIZE]:
            record = [self.text(
                "record", date=self.number(service["serviced_on"]),
                service=service_name(self.language, service),
            )]
            if service["odometer"] is not None:
                record.append(odometer_text(self.language, service["odometer"]))
            if service["notes"]:
                record.append(service["notes"])
            lines.append("\n".join(record))
        buttons = []
        if page:
            buttons.append((self.text("previous"), f"history:{car['id']}:{page - 1}"))
        if len(services) > PAGE_SIZE:
            buttons.append((self.text("next"), f"history:{car['id']}:{page + 1}"))
        self.send("\n\n".join(lines), inline_keyboard([buttons]) if buttons else None)

    def save_service(self, due_on=None):
        draft = self.draft
        cursor = self.database.execute(
            """
            INSERT INTO services (car_id, kind, name, serviced_on, odometer, notes)
            SELECT id, ?, ?, ?, ?, ? FROM cars WHERE id = ? AND chat_id = ?
            """,
            (draft["kind"], draft["name"], draft["serviced_on"], draft["odometer"],
             draft["notes"], draft["car_id"], self.id),
        )
        if not cursor.rowcount:
            self.menu(self.text("expired"))
            return
        if due_on is None:
            self.menu(self.text("saved"))
            return
        due_at = reminder_timestamp(due_on)
        self.database.execute(
            "INSERT INTO reminders (service_id, due_at, retry_at) VALUES (?, ?, ?)",
            (cursor.lastrowid, due_at, due_at),
        )
        self.menu(self.text("scheduled", due_on=self.number(due_on)))

    def confirm_prompt(self):
        draft = self.draft
        car = self.car(draft["car_id"])
        self.send(self.text(
            "confirm_prompt", car=car["name"], service=service_name(self.language, draft),
            serviced_on=self.number(draft["serviced_on"]), due_on=self.number(draft["due_on"]),
        ), inline_keyboard([[
            (self.text("confirm"), f"confirm:{draft['nonce']}"),
            (self.text("save_only"), f"save:{draft['nonce']}"),
        ]]))

    def on_callback(self, data):
        if data in ("lang:en", "lang:fa"):
            self.language = data.split(":")[1]
            self.database.execute(
                "UPDATE drivers SET language = ? WHERE chat_id = ?", (self.language, self.id)
            )
            self.menu()
            return
        history = re.fullmatch(r"history:([0-9]{1,18}):([0-9]{1,9})", data)
        if history:
            car = self.car(int(history[1]))
            if car:
                self.history(car, int(history[2]))
            return
        nonce = self.draft.get("nonce")
        if nonce and data == f"confirm:{nonce}":
            self.save_service(date.fromisoformat(self.draft["due_on"]))
        elif nonce and data == f"save:{nonce}":
            self.save_service()
        else:
            self.send(self.text("expired"))

    def on_message(self, message):
        command = message.split(maxsplit=1)[0].split("@")[0] if message.startswith("/") else ""
        if self.is_new or command == "/language" or message == self.text("language"):
            self.set_draft()
            self.send(self.text("language_prompt"), inline_keyboard([[
                ("فارسی", "lang:fa"), ("English", "lang:en"),
            ]]))
        elif command in ("/start", "/menu"):
            self.menu()
        elif command == "/cancel" or message == self.text("cancel"):
            self.menu(self.text("cancelled"))
        elif not self.draft:
            if message == self.text("register"):
                self.set_draft("car_name")
                self.prompt("car_name")
            elif message in (self.text("log"), self.text("history")):
                self.choose_car("log" if message == self.text("log") else "history")
            else:
                self.menu()
        elif not self.advance(message):
            self.send(self.text("invalid"))

    def advance(self, message):
        step = self.draft["step"]
        fields = {key: value for key, value in self.draft.items() if key != "step"}
        number = message.translate(DIGITS)

        if step == "car_name" and 1 <= len(message) <= 60:
            self.database.execute("INSERT INTO cars (chat_id, name) VALUES (?, ?)", (self.id, message))
            self.menu(self.text("car_saved", car=message))
        elif step == "choose_car" and re.fullmatch(r"[0-9]{1,18}", number):
            car = self.car(int(number))
            if not car:
                return False
            if fields["purpose"] == "history":
                self.menu()
                self.history(car)
            else:
                self.set_draft("service_kind", car_id=car["id"])
                self.prompt("service_kind", [self.text(kind) for kind in SERVICE_KINDS])
        elif step == "service_kind":
            kind = next((kind for kind in SERVICE_KINDS if message == self.text(kind)), None)
            if kind is None:
                return False
            if kind == "other":
                self.set_draft("service_name", kind=kind, **fields)
                self.prompt("service_name")
            else:
                self.ask_date(kind=kind, name=None, **fields)
        elif step == "service_name" and 1 <= len(message) <= 80:
            self.ask_date(name=message, **fields)
        elif step == "service_date":
            today = datetime.now(TEHRAN).date()
            if message == self.text("today"):
                serviced_on = today
            elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", number):
                try:
                    serviced_on = date.fromisoformat(number)
                except ValueError:
                    return False
                if serviced_on > today:
                    return False
            else:
                return False
            self.set_draft("odometer", serviced_on=serviced_on.isoformat(), **fields)
            self.prompt("odometer", [self.text("skip")])
        elif step == "odometer":
            if message == self.text("skip"):
                odometer = None
            elif re.fullmatch(r"[0-9]{1,9}", number):
                odometer = int(number)
            else:
                return False
            self.set_draft("notes", odometer=odometer, **fields)
            self.prompt("notes", [self.text("skip")])
        elif step == "notes" and len(message) <= 300:
            notes = None if message == self.text("skip") else message
            self.set_draft("months", notes=notes, **fields)
            suggested = DEFAULT_MONTHS.get(fields["kind"])
            options = [self.text("suggested", months=self.number(suggested))] if suggested else []
            self.prompt("months", [*options, self.text("none")])
        elif step == "months":
            return self.offer_reminder(message, number, fields)
        elif step == "confirm":
            self.confirm_prompt()
        else:
            return False
        return True

    def ask_date(self, **fields):
        self.set_draft("service_date", **fields)
        self.prompt("service_date", [self.text("today")])

    def offer_reminder(self, message, number, fields):
        if message == self.text("none"):
            self.save_service()
            return True
        suggested = DEFAULT_MONTHS.get(fields["kind"])
        if suggested and message == self.text("suggested", months=self.number(suggested)):
            months = suggested
        elif re.fullmatch(r"[0-9]{1,3}", number) and 1 <= int(number) <= 120:
            months = int(number)
        else:
            return False
        due_on = reminder_date(date.fromisoformat(fields["serviced_on"]), months)
        self.set_draft("confirm", due_on=due_on.isoformat(), nonce=uuid4().hex, **fields)
        self.confirm_prompt()
        return True


def handle_update(database, update):
    callback = update.get("callback_query")
    message = callback.get("message", {}) if callback else update.get("message", {})
    sender = callback["from"] if callback else message.get("from", {})
    chat_info = message.get("chat", {})
    if chat_info.get("type") != "private" or chat_info.get("id") != sender.get("id"):
        return []
    chat = Chat(database, chat_info["id"], sender.get("language_code", "en"))
    if callback:
        chat.outbox.append(("answerCallbackQuery", {"callback_query_id": callback["id"]}))
        chat.on_callback(callback.get("data", ""))
    else:
        chat.on_message((message.get("text") or "").strip())
    return chat.outbox
