"""Telegram update handling: dashboard routing, service wizard, reminders and cars."""

import html as html_lib
import json
import re
from datetime import date, timedelta
from uuid import uuid4

from . import views
from .catalog import (
    KIND_BY_CODE,
    effective_kind,
    kind_lookup,
    service_label,
    stored_kind_columns,
)
from .messages import (
    TODAY_WORDS,
    YESTERDAY_WORDS,
    ascii_digits,
    clean_text,
    date_text,
    normalize,
    parse_uint,
    tr,
)
from .schedule import (
    SNOOZE_DAYS,
    date_of_timestamp,
    parse_date,
    reminder_date,
    reminder_timestamp,
    tehran_now,
)
from .widget import answer_widget_entry, rich_entry, widget_edit_entry, widget_entry

PAGE_SIZE = 3
CARS_PER_PAGE = 3

LEGACY_ADD_CAR = {"register a car", "ثبت خودرو"}
LEGACY_LOG = {"add a service", "ثبت سرویس"}
LEGACY_HISTORY = {"service history", "سوابق سرویس"}
LEGACY_LANGUAGE = {"language / زبان", "زبان", "language"}
LEGACY_TODAY = {"today", "امروز"}


def col(row, key):
    """Read an optional column from dict-like or sqlite3.Row rows."""
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


def t(language, key, **values):
    return tr(language, key, **values)


def parse_user_date(text, today):
    norm = normalize(text)
    if norm in TODAY_WORDS:
        return today
    if norm in YESTERDAY_WORDS:
        return today - timedelta(days=1)
    cleaned = ascii_digits(text).replace(" ", "")
    day = parse_date(cleaned)
    if day is None or day > today or day < date(1970, 1, 1):
        return None
    return day


def service_entries(language, rows):
    out = []
    for row in rows:
        code = effective_kind(row)
        kind = kind_lookup(code)
        out.append({
            "id": row["id"],
            "car_id": row["car_id"],
            "code": code,
            "name": row["name"],
            "label": row["name"] or kind.label(language),
            "icon": kind.icon,
            "serviced_on": date.fromisoformat(row["serviced_on"]),
            "odometer": row["odometer"],
            "notes": row["notes"],
            "cost": col(row, "cost"),
        })
    return out


def reminder_entries(language, rows):
    out = []
    for row in rows:
        code = effective_kind(row)
        kind = kind_lookup(code)
        out.append({
            "service_id": row["service_id"],
            "car_id": row["car_id"],
            "car_name": row["car_name"],
            "code": code,
            "label": row["name"] or kind.label(language),
            "icon": kind.icon,
            "serviced_on": date.fromisoformat(row["serviced_on"]),
            "odometer": row["odometer"],
            "due_at": row["due_at"],
            "due_on": date_of_timestamp(row["due_at"]),
            "sent_at": col(row, "sent_at"),
            "failed_at": col(row, "failed_at"),
            "done_at": col(row, "done_at"),
        })
    return out


def reminder_record(language, row):
    if row is None:
        return None
    return {
        "due_at": row["due_at"],
        "due_on": date_of_timestamp(row["due_at"]),
        "sent_at": col(row, "sent_at"),
        "failed_at": col(row, "failed_at"),
        "done_at": col(row, "done_at"),
    }


class Repo:
    """All SQL for one driver chat."""

    def __init__(self, database, chat_id):
        self.db = database
        self.chat_id = chat_id

    async def cars(self):
        rows = await self.db.all(
            "SELECT id, name FROM cars WHERE chat_id = ? ORDER BY id", (self.chat_id,)
        )
        return [{"id": row["id"], "name": row["name"]} for row in rows]

    async def car(self, car_id):
        row = await self.db.one(
            "SELECT id, name FROM cars WHERE id = ? AND chat_id = ?", (car_id, self.chat_id)
        )
        return {"id": row["id"], "name": row["name"]} if row is not None else None

    async def set_language(self, language):
        await self.db.run(
            "UPDATE drivers SET language = ? WHERE chat_id = ?", (language, self.chat_id)
        )

    async def set_draft(self, draft):
        payload = json.dumps(draft, ensure_ascii=False) if draft else None
        await self.db.run("UPDATE drivers SET draft = ? WHERE chat_id = ?", (payload, self.chat_id))

    async def add_car(self, name):
        row = await self.db.one(
            "INSERT INTO cars (chat_id, name) VALUES (?, ?) RETURNING id", (self.chat_id, name)
        )
        return row["id"]

    async def rename_car(self, car_id, name):
        await self.db.run(
            "UPDATE cars SET name = ? WHERE id = ? AND chat_id = ?", (name, car_id, self.chat_id)
        )

    async def delete_car(self, car_id):
        await self.db.batch([
            (
                "DELETE FROM reminders WHERE service_id IN "
                "(SELECT id FROM services WHERE car_id = ?)",
                (car_id,),
            ),
            (
                "DELETE FROM services WHERE car_id = ? AND car_id IN "
                "(SELECT id FROM cars WHERE chat_id = ?)",
                (car_id, self.chat_id),
            ),
            ("DELETE FROM cars WHERE id = ? AND chat_id = ?", (car_id, self.chat_id)),
        ])

    async def services_for_summary(self):
        return await self.db.all(
            """
            SELECT s.car_id, s.kind, s.category, s.name, s.serviced_on, s.odometer
            FROM services s JOIN cars c ON c.id = s.car_id
            WHERE c.chat_id = ? ORDER BY s.serviced_on DESC, s.id DESC
            """,
            (self.chat_id,),
        )

    async def pending_reminders(self, car_id=None):
        sql = """
            SELECT r.service_id, r.due_at, r.retry_at, r.sent_at, r.failed_at, r.done_at,
                   s.car_id, s.kind, s.category, s.name, s.serviced_on, s.odometer,
                   c.name AS car_name
            FROM reminders r
            JOIN services s ON s.id = r.service_id
            JOIN cars c ON c.id = s.car_id
            WHERE c.chat_id = ? AND r.done_at IS NULL AND r.failed_at IS NULL
        """
        params = [self.chat_id]
        if car_id is not None:
            sql += " AND s.car_id = ?"
            params.append(car_id)
        sql += " ORDER BY r.due_at, r.service_id"
        return await self.db.all(sql, tuple(params))

    async def reminder(self, service_id):
        return await self.db.one(
            """
            SELECT r.service_id, r.due_at, r.retry_at, r.sent_at, r.failed_at, r.done_at,
                   s.car_id, s.kind, s.category, s.name, s.serviced_on, s.odometer,
                   c.name AS car_name
            FROM reminders r
            JOIN services s ON s.id = r.service_id
            JOIN cars c ON c.id = s.car_id
            WHERE r.service_id = ? AND c.chat_id = ?
            """,
            (service_id, self.chat_id),
        )

    async def reminder_of(self, service_id):
        return await self.db.one(
            "SELECT service_id, due_at, retry_at, sent_at, failed_at, done_at "
            "FROM reminders WHERE service_id = ?",
            (service_id,),
        )

    async def mark_reminder_done(self, service_id, now):
        await self.db.run(
            """
            UPDATE reminders SET done_at = ?
            WHERE service_id = ? AND service_id IN (
                SELECT s.id FROM services s JOIN cars c ON c.id = s.car_id WHERE c.chat_id = ?
            )
            """,
            (now, service_id, self.chat_id),
        )

    async def snooze_reminder(self, service_id, due_at):
        await self.db.run(
            """
            UPDATE reminders SET due_at = ?, retry_at = ?, sent_at = NULL, failed_at = NULL
            WHERE service_id = ? AND done_at IS NULL AND service_id IN (
                SELECT s.id FROM services s JOIN cars c ON c.id = s.car_id WHERE c.chat_id = ?
            )
            """,
            (due_at, due_at, service_id, self.chat_id),
        )

    async def delete_reminder(self, service_id):
        await self.db.run(
            """
            DELETE FROM reminders
            WHERE service_id = ? AND service_id IN (
                SELECT s.id FROM services s JOIN cars c ON c.id = s.car_id WHERE c.chat_id = ?
            )
            """,
            (service_id, self.chat_id),
        )

    async def add_service(self, car_id, code, name, serviced_on, odometer, notes, cost, months):
        legacy_kind, category = stored_kind_columns(code)
        statements = [(
            "INSERT INTO services (car_id, kind, category, name, serviced_on, odometer, notes, cost) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (car_id, legacy_kind, category, name, serviced_on.isoformat(), odometer, notes, cost),
        )]
        if months:
            due_on = reminder_date(serviced_on, months)
            due_at = reminder_timestamp(due_on)
            statements.append((
                "INSERT INTO reminders (service_id, due_at, retry_at) "
                "SELECT MAX(id), ?, ? FROM services WHERE car_id = ?",
                (due_at, due_at, car_id),
            ))
        await self.db.batch(statements)

    async def services_page(self, car_id, limit, offset):
        return await self.db.all(
            """
            SELECT s.* FROM services s JOIN cars c ON c.id = s.car_id
            WHERE s.car_id = ? AND c.chat_id = ?
            ORDER BY s.serviced_on DESC, s.id DESC LIMIT ? OFFSET ?
            """,
            (car_id, self.chat_id, limit, offset),
        )

    async def count_services(self, car_id):
        row = await self.db.one(
            "SELECT COUNT(*) AS n FROM services s JOIN cars c ON c.id = s.car_id "
            "WHERE s.car_id = ? AND c.chat_id = ?",
            (car_id, self.chat_id),
        )
        return row["n"]

    async def service(self, service_id):
        return await self.db.one(
            "SELECT s.*, c.name AS car_name, c.id AS car_id "
            "FROM services s JOIN cars c ON c.id = s.car_id "
            "WHERE s.id = ? AND c.chat_id = ?",
            (service_id, self.chat_id),
        )

    async def delete_service(self, service_id):
        await self.db.batch([
            ("DELETE FROM reminders WHERE service_id = ?", (service_id,)),
            (
                "DELETE FROM services WHERE id = ? AND car_id IN "
                "(SELECT id FROM cars WHERE chat_id = ?)",
                (service_id, self.chat_id),
            ),
        ])


class Chat:
    def __init__(self, database, chat_id, language, draft, now=None):
        self.db = database
        self.id = chat_id
        self.repo = Repo(database, chat_id)
        self.language = language
        self.draft = draft
        self.dt = tehran_now(now)
        self.today = self.dt.date()
        self.now_ts = int(self.dt.timestamp())
        self.outbox = []
        self.widget_msg = None
        self.callback_message_id = None
        self.answer_data = None
        self.callback_toast = None
        self.drop_keyboard = False

    # ------------------------------------------------------------- utilities

    def _toast(self, key, **values):
        self.callback_toast = t(self.language, key, **values)

    def expired(self):
        self.answer_data = '{"e":"x"}'
        self.callback_toast = t(self.language, "toast_expired")

    def _show(self, screen):
        if self.widget_msg is not None:
            self.outbox.append(widget_edit_entry(self.id, self.widget_msg, screen))
        else:
            self.outbox.append(widget_entry(self.id, screen, remove_keyboard=self.drop_keyboard))

    def _show_at(self, message_id, screen):
        if message_id:
            self.outbox.append(widget_edit_entry(self.id, message_id, screen))
        else:
            self.outbox.append(widget_entry(self.id, screen))

    async def _save_draft(self, draft):
        self.draft = draft or {}
        await self.repo.set_draft(self.draft)

    async def _expired_home(self):
        self.expired()
        await self._save_draft({})
        self._show(await self.home_screen())

    async def summary(self, cars):
        marks = {
            car["id"]: {"odometer": None, "last_label": None, "due_on": None, "reminder_count": 0}
            for car in cars
        }
        for row in await self.repo.services_for_summary():
            info = marks.get(row["car_id"])
            if info is None:
                continue
            if info["last_label"] is None:
                info["last_label"] = service_label(self.language, row)
            if info["odometer"] is None and row["odometer"] is not None:
                info["odometer"] = row["odometer"]
        for row in await self.repo.pending_reminders():
            info = marks.get(row["car_id"])
            if info is None:
                continue
            if info["due_on"] is None:
                info["due_on"] = date_of_timestamp(row["due_at"])
            info["reminder_count"] += 1
        return marks

    async def home_screen(self, caption=None):
        cars = await self.repo.cars()
        summary = await self.summary(cars)
        return views.home_view(self.language, cars, summary, self.today, caption=caption)

    async def car_screen(self, car):
        rows = await self.repo.pending_reminders(car["id"])
        reminders = reminder_entries(self.language, rows)
        km = None
        for row in await self.repo.services_for_summary():
            if row["car_id"] == car["id"] and row["odometer"] is not None:
                km = row["odometer"]
                break
        return views.car_view(self.language, car, km, reminders, self.today)

    async def history_screen(self, car, page):
        total = await self.repo.count_services(car["id"])
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = max(0, min(page, pages - 1))
        rows = await self.repo.services_page(car["id"], PAGE_SIZE, page * PAGE_SIZE)
        records = service_entries(self.language, rows)
        return views.history_view(self.language, car, records, page, total)

    async def reminders_screen(self, car=None):
        rows = await self.repo.pending_reminders(car["id"] if car else None)
        items = reminder_entries(self.language, rows)
        if car is not None:
            return views.reminders_view(
                self.language, items, self.today, sub=car["name"],
                back_action=f"car:{car['id']}", show_all_chip=True,
                caption=f"🔔 {t(self.language, 'reminders')} · {car['name']}",
            )
        return views.reminders_view(self.language, items, self.today)

    # ------------------------------------------------------------- commands & text

    async def on_command(self, text):
        command = text.split(maxsplit=1)[0].split("@")[0].lower()
        self.drop_keyboard = True
        if command in ("/start", "/menu", "/home"):
            await self._save_draft({})
            self._show(await self.home_screen())
        elif command == "/quick":
            await self.action_pick(quick=True)
        elif command in ("/add", "/service"):
            await self.action_pick()
        elif command == "/cars":
            await self.action_cars()
        elif command in ("/reminders", "/rem"):
            await self._save_draft({})
            self._show(await self.reminders_screen())
        elif command in ("/language", "/lang"):
            await self._save_draft({})
            self.outbox.append(rich_entry(self.id, views.language_message(self.language)))
        elif command == "/cancel":
            await self._save_draft({})
            self._show(await self.home_screen())
        else:
            self.outbox.append(rich_entry(self.id, views.help_message(self.language)))

    async def on_message(self, text):
        text = text.strip()
        if text.startswith("/"):
            await self.on_command(text)
            return
        if not text:
            await self.on_stray()
            return
        stage = self.draft.get("stage", "")
        if stage.startswith("in_"):
            await self.on_input(text)
            return
        label = normalize(text)
        if label in LEGACY_ADD_CAR:
            self.drop_keyboard = True
            await self.start_add_car()
        elif label in LEGACY_LOG:
            self.drop_keyboard = True
            await self.action_pick()
        elif label in LEGACY_HISTORY:
            self.drop_keyboard = True
            await self.action_cars()
        elif label in LEGACY_LANGUAGE:
            await self.on_command("/language")
        else:
            await self.on_stray()

    async def on_stray(self):
        self.drop_keyboard = True
        if self.draft.get("car") or self.draft.get("stage"):
            self.outbox.append(rich_entry(self.id, views.note_message(
                self.language,
                t(self.language, "hint_title"),
                [t(self.language, "use_buttons_hint")],
                keyboard={"inline_keyboard": [[
                    {"text": t(self.language, "home"), "callback_data": "home", "style": "primary"},
                ]]},
            )))
            return
        self._show(await self.home_screen(caption=t(self.language, "stray_caption")))

    async def on_input(self, text):
        stage = self.draft.get("stage", "")
        wm = self.draft.get("wm")

        def note(key):
            self.outbox.append(rich_entry(self.id, views.note_message(
                self.language, t(self.language, "invalid_title"), [t(self.language, key)]
            )))

        def show(screen):
            self._show_at(wm, screen)

        if stage == "in_car_name":
            name = clean_text(text, 40)
            if name is None:
                note("invalid_car_name")
                return
            car_id = self.draft.get("car")
            await self._save_draft({})
            if car_id:
                await self.repo.rename_car(car_id, name)
                car = await self.repo.car(car_id)
                if car is None:
                    self._show_at(wm, await self.home_screen())
                    return
                show(await self.car_screen(car))
            else:
                await self.repo.add_car(name)
                show(await self.home_screen())
            return

        if not self.draft.get("car"):
            await self._save_draft({})
            show(await self.home_screen())
            return
        car = await self.repo.car(self.draft["car"])
        if car is None:
            await self._save_draft({})
            show(await self.home_screen())
            return

        if stage == "in_svc_name":
            name = clean_text(text, 80)
            if name is None:
                note("invalid_service_name")
                return
            draft = {**self.draft, "name": name, "stage": "date", "wm": wm}
            draft.pop("n", None)
            await self._save_draft(draft)
            show(views.date_view(self.language, draft, car, self.today))
            return

        if stage == "in_date":
            day = parse_user_date(text, self.today)
            if day is None:
                note("invalid_date")
                return
            draft = {**self.draft, "date": day.isoformat(), "stage": "months", "wm": wm}
            draft.pop("n", None)
            await self._save_draft(draft)
            show(views.months_view(self.language, draft, car, self.today))
            return

        if stage == "in_months":
            months = parse_uint(text, 120)
            if not months or months < 1:
                note("invalid_months")
                return
            draft = {**self.draft, "months": months, "stage": "confirm", "wm": wm}
            draft.pop("n", None)
            await self._save_draft(draft)
            show(views.confirm_view(self.language, draft, car, self.today))
            return

        limits = {"in_km": ("km", 9_999_999), "in_cost": ("cost", 999_999_999_999)}
        if stage in limits:
            field, limit = limits[stage]
            value = parse_uint(text, limit)
            if value is None:
                note("invalid_number")
                return
            draft = {**self.draft, field: value, "stage": "confirm", "wm": wm}
            draft.pop("n", None)
            await self._save_draft(draft)
            show(views.confirm_view(self.language, draft, car, self.today))
            return

        if stage == "in_notes":
            notes = clean_text(text, 300)
            if notes is None:
                note("invalid_notes")
                return
            draft = {**self.draft, "notes": notes, "stage": "confirm", "wm": wm}
            draft.pop("n", None)
            await self._save_draft(draft)
            show(views.confirm_view(self.language, draft, car, self.today))
            return

        await self._save_draft({})
        show(await self.home_screen())

    # ------------------------------------------------------------- actions

    async def start_add_car(self):
        nonce = uuid4().hex
        draft = {"flow": "car", "stage": "in_car_name", "n": nonce, "wm": self.widget_msg}
        await self._save_draft(draft)
        self._show(views.wait_view(self.language, t(self.language, "prompt_car_title"), nonce))
        self.outbox.append(rich_entry(self.id, views.car_name_prompt(self.language)))

    async def action_pick(self, page=0, quick=False):
        await self._save_draft({})
        cars = await self.repo.cars()
        if not cars:
            self._show(await self.home_screen())
        elif len(cars) == 1:
            if quick:
                self._show(views.quick_view(self.language, cars[0]))
            else:
                self._show(views.kinds_view(self.language, cars[0]))
        else:
            pages = max(1, (len(cars) + CARS_PER_PAGE - 1) // CARS_PER_PAGE)
            page = max(0, min(page, pages - 1))
            chunk = cars[page * CARS_PER_PAGE:(page + 1) * CARS_PER_PAGE]
            summary = await self.summary(chunk)
            self._show(views.pick_car_view(
                self.language, chunk, summary, self.today, quick=quick, page=page, pages=pages
            ))

    async def action_cars(self, page=0):
        await self._save_draft({})
        cars = await self.repo.cars()
        if not cars:
            self._show(await self.home_screen())
            return
        pages = max(1, (len(cars) + CARS_PER_PAGE - 1) // CARS_PER_PAGE)
        page = max(0, min(page, pages - 1))
        chunk = cars[page * CARS_PER_PAGE:(page + 1) * CARS_PER_PAGE]
        summary = await self.summary(chunk)
        self._show(views.cars_view(
            self.language, chunk, summary, self.today, page=page, pages=pages, total_count=len(cars)
        ))

    async def on_action(self, action, widget_msg=None):
        self.widget_msg = widget_msg
        from_notice = False
        if action.startswith("n:"):
            from_notice = True
            action = action[2:]

        def notice_note(title, lines):
            if self.callback_message_id:
                self.outbox.append(
                    views.edit_prompt_note(self.id, self.callback_message_id, self.language, title, lines)
                )
                return True
            return False

        # ---------------------------------------------------------------- navigation
        if action == "home":
            await self._save_draft({})
            self._show(await self.home_screen())
            return
        if action == "cars":
            await self.action_cars()
            return
        match = re.fullmatch(r"cars:(\d{1,4})", action)
        if match:
            await self.action_cars(int(match[1]))
            return
        if action == "pick":
            await self.action_pick()
            return
        match = re.fullmatch(r"pick:(\d{1,4})", action)
        if match:
            await self.action_pick(int(match[1]))
            return
        if action == "quick":
            await self.action_pick(quick=True)
            return
        match = re.fullmatch(r"qpick:(\d{1,4})", action)
        if match:
            await self.action_pick(int(match[1]), quick=True)
            return

        match = re.fullmatch(r"quick:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            self._show(views.quick_view(self.language, car))
            return

        match = re.fullmatch(r"qk:(\d{1,12}):([a-z_]{2,16})", action)
        if match:
            car = await self.repo.car(int(match[1]))
            kind = KIND_BY_CODE.get(match[2])
            if car is None or kind is None or not kind.months:
                await self._expired_home()
                return
            await self._save_draft({})
            await self.repo.add_service(
                car["id"], kind.code, None, self.today, None, None, None, kind.months
            )
            draft = {
                "kind": kind.code, "name": None, "date": self.today.isoformat(),
                "months": kind.months, "car": car["id"],
            }
            self._show(views.done_view(self.language, draft, car, self.today))
            self._toast("toast_saved")
            return

        # ---------------------------------------------------------------- cars
        match = re.fullmatch(r"car:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            self._show(await self.car_screen(car))
            return

        if action == "add_car":
            await self.start_add_car()
            return

        match = re.fullmatch(r"ren:(\d{1,12})", action)
        if match:
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            nonce = uuid4().hex
            draft = {"flow": "car", "stage": "in_car_name", "car": car["id"], "n": nonce, "wm": widget_msg}
            await self._save_draft(draft)
            self._show(views.wait_view(
                self.language, t(self.language, "prompt_rename_title"), nonce,
                sub=car["name"], card=("✏️", car["name"], "", "", 0, ""),
            ))
            self.outbox.append(rich_entry(self.id, views.car_name_prompt(self.language, rename=True)))
            return

        match = re.fullmatch(r"delc:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            self._show(views.car_delete_confirm_view(self.language, car))
            return

        match = re.fullmatch(r"delc_yes:(\d{1,12})", action)
        if match:
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            await self.repo.delete_car(car["id"])
            await self._save_draft({})
            self._show(await self.home_screen())
            self._toast("toast_deleted")
            return

        # ---------------------------------------------------------------- service wizard
        match = re.fullmatch(r"svc:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            self._show(views.kinds_view(self.language, car))
            return

        match = re.fullmatch(r"sk:(\d{1,12}):([a-z_]{2,16})", action)
        if match:
            car = await self.repo.car(int(match[1]))
            kind = KIND_BY_CODE.get(match[2])
            if car is None or kind is None:
                await self._expired_home()
                return
            draft = {
                "flow": "svc", "stage": "date", "car": car["id"], "kind": kind.code,
                "name": None, "wm": widget_msg,
            }
            if kind.code == "other":
                nonce = uuid4().hex
                draft["stage"] = "in_svc_name"
                draft["n"] = nonce
                await self._save_draft(draft)
                self._show(views.wait_view(
                    self.language, t(self.language, "prompt_service_name_title"), nonce,
                    sub=car["name"], card=(kind.icon, kind.label(self.language), car["name"], "", 0, ""),
                ))
                self.outbox.append(rich_entry(self.id, views.service_name_prompt(self.language)))
            else:
                await self._save_draft(draft)
                self._show(views.date_view(self.language, draft, car, self.today))
            return

        match = re.fullmatch(r"sd:(\d{8})", action)
        if match:
            draft = self.draft
            if draft.get("stage") != "date" or not draft.get("car") or not draft.get("kind"):
                await self._expired_home()
                return
            try:
                day = date(int(match[1][0:4]), int(match[1][4:6]), int(match[1][6:8]))
            except ValueError:
                await self._expired_home()
                return
            if day > self.today or day < date(1970, 1, 1):
                await self._expired_home()
                return
            car = await self.repo.car(draft["car"])
            if car is None:
                await self._expired_home()
                return
            draft = {**draft, "date": day.isoformat(), "stage": "months", "wm": widget_msg or draft.get("wm")}
            draft.pop("n", None)
            await self._save_draft(draft)
            self._show(views.months_view(self.language, draft, car, self.today))
            return

        if action == "sdin":
            draft = self.draft
            if draft.get("stage") != "date":
                await self._expired_home()
                return
            car = await self.repo.car(draft["car"])
            if car is None:
                await self._expired_home()
                return
            nonce = uuid4().hex
            draft = {**draft, "stage": "in_date", "n": nonce, "wm": widget_msg or draft.get("wm")}
            await self._save_draft(draft)
            self._show(views.wait_view(
                self.language, t(self.language, "prompt_date_title"), nonce, sub=car["name"],
                card=(kind_lookup(draft["kind"]).icon, views.draft_label(self.language, draft), car["name"], "", 0, ""),
            ))
            self.outbox.append(rich_entry(self.id, views.date_prompt(self.language)))
            return

        match = re.fullmatch(r"sm:(\d{1,3})", action)
        if match:
            draft = self.draft
            if draft.get("stage") != "months":
                await self._expired_home()
                return
            months = int(match[1])
            car = await self.repo.car(draft["car"])
            if car is None or months > 120:
                await self._expired_home()
                return
            draft = {**draft, "months": months, "stage": "confirm", "wm": widget_msg or draft.get("wm")}
            draft.pop("n", None)
            await self._save_draft(draft)
            self._show(views.confirm_view(self.language, draft, car, self.today))
            return

        if action == "smin":
            draft = self.draft
            if draft.get("stage") != "months":
                await self._expired_home()
                return
            car = await self.repo.car(draft["car"])
            if car is None:
                await self._expired_home()
                return
            nonce = uuid4().hex
            draft = {**draft, "stage": "in_months", "n": nonce, "wm": widget_msg or draft.get("wm")}
            await self._save_draft(draft)
            self._show(views.wait_view(
                self.language, t(self.language, "prompt_months_title"), nonce, sub=car["name"],
                card=(kind_lookup(draft["kind"]).icon, views.draft_label(self.language, draft), car["name"], "", 0, ""),
            ))
            self.outbox.append(rich_entry(self.id, views.months_prompt(self.language)))
            return

        if action == "sback":
            draft = self.draft
            if (
                not draft.get("car") or not draft.get("kind")
                or draft.get("stage") not in ("confirm", "months")
            ):
                await self._save_draft({})
                self._show(await self.home_screen())
                return
            car = await self.repo.car(draft["car"])
            if car is None:
                await self._expired_home()
                return
            draft = {**draft, "wm": widget_msg or draft.get("wm")}
            draft.pop("n", None)
            if draft["stage"] == "confirm":
                draft["stage"] = "months"
                await self._save_draft(draft)
                self._show(views.months_view(self.language, draft, car, self.today))
            else:
                draft["stage"] = "date"
                draft.pop("date", None)
                await self._save_draft(draft)
                self._show(views.date_view(self.language, draft, car, self.today))
            return

        for field, trigger in (("km", "ekm"), ("notes", "enotes"), ("cost", "ecost")):
            if action == trigger:
                draft = self.draft
                if draft.get("stage") != "confirm":
                    await self._expired_home()
                    return
                car = await self.repo.car(draft["car"])
                if car is None:
                    await self._expired_home()
                    return
                nonce = uuid4().hex
                draft = {**draft, "stage": f"in_{field}", "n": nonce, "wm": widget_msg or draft.get("wm")}
                await self._save_draft(draft)
                self._show(views.wait_view(
                    self.language, t(self.language, f"prompt_{field}_title"), nonce, sub=car["name"],
                    card=(kind_lookup(draft["kind"]).icon, views.draft_label(self.language, draft), car["name"], "", 0, ""),
                    skip=True,
                ))
                self.outbox.append(rich_entry(self.id, views.field_prompt(self.language, field)))
                return

        if action == "ok":
            draft = self.draft
            kind = KIND_BY_CODE.get(draft.get("kind"))
            if draft.get("stage") != "confirm" or not draft.get("date") or kind is None:
                await self._expired_home()
                return
            car = await self.repo.car(draft["car"])
            if car is None:
                await self._expired_home()
                return
            service_day = date.fromisoformat(draft["date"])
            months = draft.get("months") or 0
            name = draft.get("name") if kind.code == "other" else None
            await self.repo.add_service(
                car["id"], kind.code, name, service_day,
                draft.get("km"), draft.get("notes"), draft.get("cost"), months,
            )
            await self._save_draft({})
            self._show(views.done_view(self.language, draft, car, self.today))
            self._toast("toast_saved")
            return

        if action == "cancel":
            await self._save_draft({})
            self._show(await self.home_screen())
            self._toast("toast_cancelled")
            return

        # ---------------------------------------------------------------- reminder actions
        if action == "reminders":
            await self._save_draft({})
            self._show(await self.reminders_screen())
            return

        match = re.fullmatch(r"carrem:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            self._show(await self.reminders_screen(car))
            return

        match = re.fullmatch(r"rem:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            row = await self.repo.reminder(int(match[1]))
            if row is None:
                self.expired()
                self._show(await self.reminders_screen())
                return
            rem = reminder_entries(self.language, [row])[0]
            self._show(views.reminder_detail_view(self.language, rem, self.today))
            return

        match = re.fullmatch(r"rdone:(\d{1,12})", action)
        if match:
            row = await self.repo.reminder(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            rem = reminder_entries(self.language, [row])[0]
            await self.repo.mark_reminder_done(rem["service_id"], self.now_ts)
            await self._save_draft({})
            self._toast("toast_done")
            if from_notice and widget_msg is None:
                notice_note(t(self.language, "reminder_done_title"), [
                    f"<b>{html_lib.escape(rem['car_name'])} · {html_lib.escape(rem['label'])}</b>",
                    t(self.language, "reminder_done_line"),
                ])
            else:
                self._show(views.reminder_status_view(self.language, "done", rem, self.today))
            return

        match = re.fullmatch(r"rsnooze:(\d{1,12})", action)
        if match:
            row = await self.repo.reminder(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            rem = reminder_entries(self.language, [row])[0]
            if rem["done_at"] or rem["failed_at"]:
                await self._expired_home()
                return
            new_due = self.today + timedelta(days=SNOOZE_DAYS)
            new_ts = reminder_timestamp(new_due)
            await self.repo.snooze_reminder(rem["service_id"], new_ts)
            await self._save_draft({})
            self._toast("toast_snoozed")
            if from_notice and widget_msg is None:
                notice_note(t(self.language, "reminder_snoozed_title"), [
                    f"<b>{html_lib.escape(rem['car_name'])} · {html_lib.escape(rem['label'])}</b>",
                    t(
                        self.language, "reminder_snoozed_line",
                        date=date_text(self.language, new_due),
                        rel=views.due_relative(self.language, new_due, self.today),
                    ),
                ])
            else:
                self._show(views.reminder_status_view(self.language, "snoozed", rem, self.today, new_due=new_due))
            return

        match = re.fullmatch(r"rdel:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            row = await self.repo.reminder(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            rem = reminder_entries(self.language, [row])[0]
            self._show(views.reminder_confirm_delete_view(self.language, rem, self.today))
            return

        match = re.fullmatch(r"rdel_yes:(\d{1,12})", action)
        if match:
            row = await self.repo.reminder(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            rem = reminder_entries(self.language, [row])[0]
            await self.repo.delete_reminder(rem["service_id"])
            await self._save_draft({})
            self._toast("toast_deleted")
            if from_notice and widget_msg is None:
                notice_note(t(self.language, "reminder_deleted_title"), [
                    f"<b>{html_lib.escape(rem['car_name'])} · {html_lib.escape(rem['label'])}</b>",
                    t(self.language, "reminder_deleted_line"),
                ])
            else:
                self._show(views.reminder_status_view(self.language, "deleted", rem, self.today))
            return

        # ---------------------------------------------------------------- history & records
        match = re.fullmatch(r"hist:(\d{1,12}):(\d{1,4})", action)
        if match:
            await self._save_draft({})
            car = await self.repo.car(int(match[1]))
            if car is None:
                await self._expired_home()
                return
            self._show(await self.history_screen(car, int(match[2])))
            return

        match = re.fullmatch(r"rec:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            row = await self.repo.service(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            car = {"id": row["car_id"], "name": row["car_name"]}
            record = service_entries(self.language, [row])[0]
            rem = reminder_record(self.language, await self.repo.reminder_of(record["id"]))
            self._show(views.record_view(self.language, record, car, rem, self.today))
            return

        match = re.fullmatch(r"delr:(\d{1,12})", action)
        if match:
            await self._save_draft({})
            row = await self.repo.service(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            car = {"id": row["car_id"], "name": row["car_name"]}
            record = service_entries(self.language, [row])[0]
            self._show(views.record_delete_confirm_view(self.language, record, car))
            return

        match = re.fullmatch(r"delr_yes:(\d{1,12})", action)
        if match:
            row = await self.repo.service(int(match[1]))
            if row is None:
                await self._expired_home()
                return
            car = {"id": row["car_id"], "name": row["car_name"]}
            await self.repo.delete_service(row["id"])
            await self._save_draft({})
            self._show(await self.history_screen(car, 0))
            self._toast("toast_deleted")
            return

        # ---------------------------------------------------------------- language
        match = re.fullmatch(r"lang:(fa|en)", action)
        if match:
            self.language = match[1]
            await self.repo.set_language(self.language)
            self._toast("toast_lang")
            self._show(await self.home_screen())
            return

        # ---------------------------------------------------------------- prompt buttons
        match = re.fullmatch(r"p:([0-9a-f]{32}):(skip|cancel)", action)
        if match:
            nonce, op = match[1], match[2]
            draft = self.draft
            if draft.get("n") != nonce:
                self.expired()
                return
            prompt_msg = self.callback_message_id if self.widget_msg is None else None
            if op == "cancel":
                wm = widget_msg or draft.get("wm")
                await self._save_draft({})
                if prompt_msg:
                    self.outbox.append(views.edit_prompt_note(
                        self.id, prompt_msg, self.language, t(self.language, "toast_cancelled")
                    ))
                self._toast("toast_cancelled")
                screen = await self.home_screen()
                if wm:
                    self.outbox.append(widget_edit_entry(self.id, wm, screen))
                elif prompt_msg:
                    self.outbox.append(widget_entry(self.id, screen))
                else:
                    self._show(screen)
                return
            stage = draft.get("stage", "")
            if stage not in ("in_km", "in_notes", "in_cost"):
                self.expired()
                return
            field = stage[3:]
            draft = {**draft, "stage": "confirm"}
            draft.pop("n", None)
            draft[field] = None
            await self._save_draft(draft)
            car = await self.repo.car(draft["car"])
            if car is None:
                await self._expired_home()
                return
            if prompt_msg:
                self.outbox.append(views.edit_prompt_note(
                    self.id, prompt_msg, self.language, t(self.language, "toast_skipped")
                ))
            self._toast("toast_skipped")
            screen = views.confirm_view(self.language, draft, car, self.today)
            wm = widget_msg or draft.get("wm")
            if wm:
                self.outbox.append(widget_edit_entry(self.id, wm, screen))
            elif prompt_msg:
                self.outbox.append(widget_entry(self.id, screen))
            else:
                self._show(screen)
            return

        await self._expired_home()


# --------------------------------------------------------------------------- update entry points


async def open_chat(database, chat, sender, now=None):
    chat_id = chat["id"]
    row = await database.one("SELECT * FROM drivers WHERE chat_id = ?", (chat_id,))
    if row is None:
        language = "fa" if (sender.get("language_code") or "").split("-")[0] == "fa" else "en"
        await database.run(
            "INSERT INTO drivers (chat_id, language, draft) VALUES (?, ?, NULL)", (chat_id, language)
        )
        draft = {}
    else:
        language = row["language"]
        draft = json.loads(row["draft"]) if row["draft"] else {}
        if "step" in draft:
            # Draft created by the old linear wizard; start fresh.
            draft = {}
    return Chat(database, chat_id, language, draft, now=now)


async def handle_message(database, message, now=None):
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if chat.get("type") != "private" or chat.get("id") != sender.get("id"):
        return []
    entry = await open_chat(database, chat, sender, now=now)
    text = (message.get("text") or "").strip()
    if text:
        await entry.on_message(text)
    else:
        await entry.on_stray()
    return entry.outbox


async def handle_callback_query(database, query, now=None):
    message = query.get("message") or {}
    chat = message.get("chat") or {}
    sender = query.get("from") or {}
    if chat.get("type") != "private" or chat.get("id") != sender.get("id"):
        return []
    entry = await open_chat(database, chat, sender, now=now)
    entry.callback_message_id = message.get("message_id")
    await entry.on_action(query.get("data") or "", widget_msg=None)
    answer = {"callback_query_id": query["id"]}
    if entry.callback_toast:
        answer["text"] = entry.callback_toast[:200]
    return [{"method": "answerCallbackQuery", "params": answer, "fallback": None}] + entry.outbox


async def handle_widget_query(database, query, now=None):
    chat = query.get("chat") or {}
    sender = query.get("from") or {}
    if chat.get("type") != "private" or chat.get("id") != sender.get("id"):
        return [answer_widget_entry(query["id"], '{"e":"x"}')]
    entry = await open_chat(database, chat, sender, now=now)
    await entry.on_action(query.get("data") or "", widget_msg=query.get("message_id"))
    return [answer_widget_entry(query["id"], entry.answer_data)] + entry.outbox


async def handle_update(database, update, now=None):
    """Return the ordered outbox entries for one Telegram update."""
    widget_query = update.get("widget_query")
    if isinstance(widget_query, dict) and "id" in widget_query:
        return await handle_widget_query(database, widget_query, now=now)
    callback = update.get("callback_query")
    if isinstance(callback, dict) and "id" in callback:
        return await handle_callback_query(database, callback, now=now)
    message = update.get("message")
    if isinstance(message, dict):
        return await handle_message(database, message, now=now)
    return []
