"""End-to-end tests for the bilingual glass-dashboard bot.

Flows are driven through ``Harness``, an in-memory Telegram + SQLite simulator
that renders ``sendWidget``/``editMessageWidgetData`` calls as widget state and
lets tests tap glass buttons or press inline buttons exactly like a user.
"""

import asyncio
import json
import re
import unittest
from datetime import date, timedelta

from car_tracker import views, widget
from car_tracker.bot import PAGE_SIZE, handle_update
from car_tracker.messages import MESSAGES, date_text, fa_digits
from car_tracker.reminders import DUE_REMINDERS, reminder_entries
from car_tracker.schedule import (
    JALALI_MONTHS,
    date_of_timestamp,
    gregorian_to_jalali,
    jalali_to_gregorian,
    parse_date,
    reminder_timestamp,
)
from car_tracker.storage import open_database

from .harness import (
    Harness,
    all_buttons,
    find_action,
    find_label,
    state_actions,
    state_texts,
)

TODAY = date(2026, 12, 30)


class WidgetAssetTests(unittest.TestCase):
    def test_widget_fits_telegram_limits(self):
        self.assertLessEqual(widget.compressed_size(), widget.MAX_COMPRESSED_BYTES)
        self.assertLessEqual(len(widget.WIDGET_HTML.encode("utf-8")), widget.MAX_HTML_BYTES)
        self.assertNotIn("\x00", widget.WIDGET_HTML)

    def test_widget_stays_inside_telegram_widget_profile(self):
        html = widget.WIDGET_HTML
        # At most two elements in the whole widget may use backdrop-filter.
        self.assertLessEqual(html.count("backdrop-filter"), 2)
        self.assertIsNone(re.search(r"\d(?:\.\d+)?(?:d|s|l)?vh\b", html))
        for banned in (
            "overflow:auto", "overflow:scroll", "position:sticky", "margin-inline",
            "padding-inline", "padding-block", "margin-block", "oklch(", "color-mix(",
            "clip-path", "@font-face", ":has(", "line-clamp", "text-shadow",
        ):
            self.assertNotIn(banned, html, banned)
        # Offline sandbox: no external resources, no network calls.
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("fetch(", html)
        self.assertNotIn("<img", html)
        self.assertEqual(html.count("<script"), 1)
        self.assertEqual(html.count("<style"), 1)

    def test_script_parses_in_node(self):
        import shutil
        import subprocess
        import tempfile

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        script = widget.WIDGET_HTML.split("<script>", 1)[1].rsplit("</script>", 1)[0]
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as handle:
            handle.write(script)
            path = handle.name
        result = subprocess.run([node, "--check", path], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_screen_state_stays_within_1024_bytes(self):
        cars = [{"id": i, "name": "پژو ۲۰۶ سفید فول اتوماتیک" * 1} for i in range(1, 6)]
        summary = {
            i: {
                "odometer": 128450,
                "last_label": "تعویض روغن موتور و فیلتر روغن",
                "due_on": TODAY + timedelta(days=i * 3),
                "reminder_count": 2,
            }
            for i in range(1, 6)
        }
        long_draft = {
            "kind": "other", "name": "تعویض تسمه تایم و واترپمپ", "date": "2026-12-30",
            "months": 60, "km": 128450, "notes": "یادداشت طولانی " * 10, "cost": 85000000,
            "car": 1,
        }
        screens = [
            views.home_view("fa", cars, summary, TODAY),
            views.cars_view("fa", cars, summary, TODAY),
            views.kinds_view("fa", {"id": 1, "name": "پژو ۲۰۶"}),
            views.quick_view("en", {"id": 1, "name": "Peugeot 206"}),
            views.date_view("fa", {"kind": "oil", "car": 1}, {"id": 1, "name": "پژو ۲۰۶"}, TODAY),
            views.months_view("fa", {"kind": "oil", "car": 1, "date": "2026-12-30"}, {"id": 1, "name": "پژو ۲۰۶"}, TODAY),
            views.confirm_view("fa", long_draft, {"id": 1, "name": "پژو ۲۰۶"}, TODAY),
            views.done_view("fa", long_draft, {"id": 1, "name": "پژو ۲۰۶"}, TODAY),
            views.wait_view("fa", "تاریخ سرویس", "a" * 32, sub="پژو ۲۰۶"),
            views.reminder_notification("en", {
                "service_id": 1, "car_id": 1, "car_name": "Peugeot 206", "kind": "oil",
                "label": "Oil change", "icon": "🛢️", "serviced_on": date(2026, 12, 30),
                "odometer": 128450, "due_on": date(2027, 6, 30),
            }, TODAY),
        ]
        for screen in screens:
            payload = widget.state_json(screen.state)
            self.assertLessEqual(len(payload.encode("utf-8")), widget.MAX_STATE_BYTES, payload)
            # The serializer used on the wire matches state_size().
            self.assertEqual(widget.state_size(screen.state), len(payload.encode("utf-8")))

    def test_calendar_math_and_date_formatting(self):
        day = date(2026, 12, 30)
        self.assertEqual(gregorian_to_jalali(day), (1405, 10, 9))
        self.assertEqual(jalali_to_gregorian(1405, 10, 9), day)
        self.assertEqual(JALALI_MONTHS[9], "دی")
        self.assertEqual(date_text("fa", day), fa_digits("9 دی 1405"))
        self.assertEqual(date_text("en", day), "30 Dec 2026")
        self.assertEqual(date_text("fa", day, short=True), fa_digits("9 دی"))
        self.assertEqual(date_text("en", day, short=True), "30 Dec")
        # Invalid Jalali day (Dey has 30 days) must not roll over.
        self.assertIsNone(parse_date("1405-10-31"))
        self.assertEqual(parse_date("1405/10/09"), day)
        self.assertEqual(parse_date("2026.12.30"), day)
        cursor = date(1990, 1, 1)
        while cursor < date(2050, 1, 1):
            self.assertEqual(jalali_to_gregorian(*gregorian_to_jalali(cursor)), cursor)
            cursor += timedelta(days=37)

    def test_due_phrasing_is_natural_in_both_languages(self):
        self.assertEqual(views.due_relative("fa", TODAY, TODAY), "امروز")
        self.assertEqual(views.due_relative("en", TODAY, TODAY), "today")
        self.assertEqual(views.due_relative("fa", TODAY + timedelta(days=1), TODAY), "فردا")
        self.assertEqual(views.due_relative("en", TODAY + timedelta(days=12), TODAY), "in 12 days")
        self.assertEqual(views.due_relative("fa", TODAY + timedelta(days=12), TODAY), "۱۲ روز دیگر")
        self.assertEqual(views.due_relative("fa", date(2027, 6, 30), TODAY), "۶ ماه دیگر")
        self.assertEqual(views.due_relative("en", date(2027, 6, 30), TODAY), "in 6 months")
        self.assertEqual(views.due_relative("en", TODAY - timedelta(days=3), TODAY), "3 days overdue")
        self.assertEqual(views.due_relative("fa", TODAY - timedelta(days=75), TODAY), "۲ ماه گذشته")
        badge, tone = views.due_badge("fa", date(2027, 6, 30), TODAY)
        self.assertEqual((badge, tone), (fa_digits("9 تیر"), 0))
        self.assertEqual(views.due_badge("fa", date(2027, 6, 30), TODAY, show_date=False), ("", 0))
        self.assertEqual(views.due_badge("en", TODAY - timedelta(days=2), TODAY), ("2 d late", 2))
        self.assertEqual(views.due_badge("en", TODAY + timedelta(days=5), TODAY), ("in 5 d", 1))

    def test_both_languages_are_complete(self):
        self.assertEqual(set(MESSAGES["en"]), set(MESSAGES["fa"]))
        for language, table in MESSAGES.items():
            for key, value in table.items():
                if isinstance(value, str):
                    self.assertTrue(value.strip(), f"{language}.{key}")
                else:
                    self.assertTrue(value, key)
        for key, value in MESSAGES["fa"].items():
            if not isinstance(value, str) or key in ("help_commands", "invalid_date", "language_name"):
                continue
            # Persian copy uses Persian digits in prose. Product grades like
            # "۵W-30" keep the Latin part of the grade on purpose.
            self.assertIsNone(
                re.search(r"[0-9]", value.replace("۵W-30", "")),
                f"ASCII digit in fa.{key}: {value}",
            )

    def test_packaging_metadata_supports_workers_builds(self):
        import tomllib
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        # Workers Builds runs `pip install .`; without an explicit package list
        # setuptools flat-layout discovery fails on multiple top-level dirs.
        self.assertIn("build-system", data)
        self.assertEqual(data["build-system"]["build-backend"], "setuptools.build_meta")
        self.assertEqual(data["tool"]["setuptools"]["packages"], ["car_tracker"])
        self.assertRegex(data["project"]["version"], r"^\d+\.\d+\.\d+$")
        self.assertIn("workers-py", " ".join(data["dependency-groups"]["dev"]))

    def test_language_toggle_shows_the_other_languages_own_name(self):
        fa_labels = [b["label"] for b in all_buttons(views.home_view("fa", [], {}, TODAY).state)]
        en_labels = [b["label"] for b in all_buttons(views.home_view("en", [], {}, TODAY).state)]
        self.assertIn("English", fa_labels)
        self.assertIn("فارسی", en_labels)


class FlowTests(unittest.TestCase):
    # ------------------------------------------------------------------ onboarding & cars

    def test_start_creates_empty_persian_garage(self):
        h = Harness(language_code="fa-IR")
        out = h.command("/start")
        self.assertEqual(out[0]["method"], "sendWidget")
        self.assertEqual(out[0]["params"]["reply_markup"], {"remove_keyboard": True})
        state = h.state()
        self.assertEqual(state["l"], "fa")
        self.assertEqual(len(state["c"]), 3)  # onboarding steps
        self.assertEqual(find_action(state, "add_car"), "add_car")
        self.assertIn("lang:en", state_actions(state))
        self.assertEqual(state["a"][0][0], "افزودن خودرو")
        self.assertEqual(h.new_outbox[0]["fallback"]["method"], "sendRichMessage")
        self.assertEqual(h.new_outbox[0]["fallback"]["fallback"]["method"], "sendMessage")

    def test_english_default_for_non_persian_users(self):
        h = Harness(language_code="de-DE")
        h.command("/start")
        state = h.state()
        self.assertEqual(state["l"], "en")
        self.assertEqual(state["a"][0][0], "Add a car")
        self.assertIn("lang:fa", state_actions(state))

    def test_add_car_with_prompt_and_in_place_widget_update(self):
        h = Harness()
        h.command("/start")
        h.tap("add_car")
        # 1. answer widget query, 2. wait view edit, 3. rich prompt
        self.assertEqual(h.methods(), ["answerWidgetQuery", "editMessageWidgetData", "sendRichMessage"])
        prompt = h.new_outbox[2]
        self.assertTrue(prompt["params"]["rich_message"]["is_rtl"])
        self.assertIn("افزودن خودرو", prompt["params"]["rich_message"]["html"])
        # Prompt messages are pure guidance; the glass wait card carries Cancel.
        self.assertNotIn("reply_markup", prompt["params"])
        self.assertEqual(prompt["fallback"]["method"], "sendMessage")
        cancel_action = h.state()["a"][0][1]
        self.assertRegex(cancel_action, r"^p:[0-9a-f]{32}:cancel$")
        self.assertEqual(cancel_action, f"p:{h.draft()['n']}:cancel")
        self.assertEqual(h.state()["f"], "پاسخ را در چت زیر بنویسید ⬇️")
        self.assertEqual(h.draft()["stage"], "in_car_name")

        widgets_before = len(h.widgets)
        out = h.send("پژو ۲۰۶")
        self.assertEqual(len(h.widgets), widgets_before)
        self.assertEqual(h.methods(out), ["editMessageWidgetData"])
        state = h.state()
        self.assertEqual(state["h"][0], "گاراژ من")
        self.assertEqual(state["c"][0][1], "پژو ۲۰۶")
        self.assertEqual(state["c"][0][2], "هنوز سرویسی ثبت نشده")
        self.assertEqual(h.draft(), {})
        self.assertEqual(len(h.cars()), 1)

    def test_invalid_car_name_then_valid(self):
        h = Harness()
        h.command("/start")
        h.tap("add_car")
        h.send("x" * 41)
        self.assertEqual(h.new_outbox[0]["method"], "sendRichMessage")
        self.assertIn("۴۰", h.new_outbox[0]["params"]["rich_message"]["html"])
        self.assertEqual(h.draft()["stage"], "in_car_name")
        self.assertEqual(len(h.cars()), 0)
        h.send("سمند EF7")
        self.assertEqual(len(h.cars()), 1)
        self.assertEqual(h.state()["c"][0][1], "سمند EF7")

    def test_home_shows_three_cars_and_all_cars_view_is_paginated(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        for index in range(5):
            h.add_car(f"Car {index + 1}")
        home = h.state()
        self.assertEqual(len(home["c"]), 3)
        self.assertIn("cars", state_actions(home))
        h.tap("cars")
        all_cars = h.state()
        self.assertEqual(len(all_cars["c"]), 3)
        self.assertEqual(all_cars["h"][0], "My cars")
        self.assertEqual(all_cars["h"][2], "1/2")
        self.assertIn("cars:1", state_actions(all_cars))
        h.tap("cars:1")
        page2 = h.state()
        self.assertEqual(len(page2["c"]), 2)
        self.assertEqual(page2["c"][0][1], "Car 4")
        self.assertIn("cars:0", state_actions(page2))
        h.tap("cars:0")
        h.tap("car:3")
        self.assertEqual(h.state()["h"][0], "Car 3")
        # /add with several cars opens the paginated car picker.
        h.command("/add")
        picker = h.state()
        self.assertEqual(picker["h"][0], "Log a service")
        self.assertEqual(picker["h"][2], "1/2")
        self.assertIn("pick:1", state_actions(picker))
        h.tap("pick:1")
        self.assertEqual(h.state()["h"][2], "2/2")
        # /quick with several cars opens the quick picker.
        h.command("/quick")
        qpick = h.state()
        self.assertEqual(qpick["h"][0], "Quick log")
        self.assertIn("qpick:1", state_actions(qpick))
        h.tap("qpick:1")
        self.assertEqual(len(h.state()["c"]), 2)
        h.tap("quick:5")
        self.assertEqual(h.state()["h"][0], "Quick log")
        self.assertIn("qk:5:oil", state_actions(h.state()))

    def test_rename_and_delete_car(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("quick")
        h.tap("qk:1:oil")
        h.tap("car:1")
        h.tap("ren:1")
        self.assertEqual(h.draft()["stage"], "in_car_name")
        h.send("پژو ۲۰۷")
        state = h.state()
        self.assertEqual(state["h"][0], "پژو ۲۰۷")
        self.assertEqual(h.cars()[0]["name"], "پژو ۲۰۷")
        h.tap("delc:1")
        self.assertEqual(h.state()["h"][0], "حذف خودرو؟")
        confirm_buttons = [
            b for row in h.new_outbox[1]["fallback"]["fallback"]["params"]["reply_markup"]["inline_keyboard"]
            for b in row
        ]
        self.assertTrue(any(b.get("style") == "danger" for b in confirm_buttons))
        h.tap("delc_yes:1")
        self.assertEqual(h.state()["h"][0], "بیایید گاراژ شما را راه بیندازیم")
        self.assertEqual(h.cars(), [])
        self.assertEqual(h.services(), [])
        self.assertEqual(h.reminders(), [])
        self.assertIsNone(h.last_answer("widget_query_id").get("data"))

    # ------------------------------------------------------------------ service wizard

    def test_full_service_flow_persian(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        kinds = h.state()
        self.assertEqual(kinds["h"][0], "نوع سرویس")
        self.assertEqual(kinds["h"][1], "پژو ۲۰۶")
        self.assertEqual(kinds["h"][2], "۱ از ۳")
        self.assertEqual(len(kinds["g"]), 12)
        self.assertIn("sk:1:oil", state_actions(kinds))
        self.assertIn("sk:1:oil_filter", state_actions(kinds))
        h.tap("sk:1:oil")
        date_view = h.state()
        self.assertEqual(date_view["h"][0], "تاریخ سرویس")
        self.assertEqual(date_view["h"][2], "۲ از ۳")
        self.assertIn("sd:20261230", state_actions(date_view))
        self.assertIn("sd:20261229", state_actions(date_view))
        self.assertIn("sdin", state_actions(date_view))
        h.tap("sd:20261230")
        months = h.state()
        self.assertEqual(months["h"][0], "یادآوری")
        self.assertEqual(months["h"][2], "۳ از ۳")
        self.assertEqual(find_label(months, "۶ ماه بعد"), "sm:6")
        self.assertIn("sm:0", state_actions(months))
        self.assertIn("smin", state_actions(months))
        self.assertIn("۶ ماه", state_texts(months))
        self.assertIn("۶ ماه دیگر", state_texts(months))
        h.tap("sm:6")
        confirm = h.state()
        self.assertEqual(confirm["h"][0], "تأیید سرویس")
        self.assertIn("ok", state_actions(confirm))
        self.assertIn("ekm", state_actions(confirm))
        self.assertIn("۹ تیر ۱۴۰۶", state_texts(confirm))
        self.assertIn("۶ ماه دیگر", state_texts(confirm))
        self.assertIn("ساعت ۹ صبح به وقت تهران", confirm["f"])
        h.tap("ok")
        saved = h.state()
        self.assertEqual(saved["h"][0], "ثبت شد")
        self.assertIn("home", state_actions(saved))
        services = h.services()
        self.assertEqual(len(services), 1)
        row = services[0]
        self.assertEqual(row["kind"], "oil")
        self.assertEqual(row["category"], "oil")
        self.assertEqual(row["serviced_on"], "2026-12-30")
        self.assertIsNone(row["odometer"])
        reminders = h.reminders()
        self.assertEqual(len(reminders), 1)
        self.assertEqual(date_of_timestamp(reminders[0]["due_at"]), date(2027, 6, 30))
        self.assertEqual(reminders[0]["due_at"], reminder_timestamp(date(2027, 6, 30)))
        self.assertEqual(h.draft(), {})
        # Home reflects the new state.
        h.tap("home")
        home = h.state()
        self.assertIn("روغن موتور", home["c"][0][2])
        self.assertNotIn("کیلومتر", home["c"][0][2])
        self.assertEqual(home["c"][0][3], "🔔 ۹ تیر")
        self.assertIn("۱ خودرو · ۱ یادآوری فعال", home["h"][1])

    def test_service_flow_english_with_all_optional_fields(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        h.tap("pick")
        h.tap("sk:1:other")
        self.assertEqual(h.draft()["stage"], "in_svc_name")
        self.assertEqual(h.new_outbox[1]["method"], "editMessageWidgetData")
        self.assertTrue(h.new_outbox[2]["params"]["rich_message"]["html"].startswith("<h4>Service name"))
        h.send("Timing belt replacement")
        self.assertEqual(h.state()["h"][0], "Service date")
        self.assertEqual(h.state()["h"][2], "2/3")
        # Custom date through the prompt flow (Gregorian).
        h.tap("sdin")
        self.assertEqual(h.draft()["stage"], "in_date")
        prompt = h.new_outbox[2]
        self.assertEqual(prompt["method"], "sendRichMessage")
        self.assertIn("YYYY-MM-DD", prompt["params"]["rich_message"]["html"])
        h.send("2026-12-01")
        self.assertEqual(h.state()["h"][0], "Reminder")
        # Custom months through the prompt flow with validation.
        h.tap("smin")
        self.assertEqual(h.draft()["stage"], "in_months")
        h.send("121")
        self.assertEqual(h.new_outbox[0]["method"], "sendRichMessage")
        self.assertIn("120", h.new_outbox[0]["params"]["rich_message"]["html"])
        self.assertEqual(h.draft()["stage"], "in_months")
        h.send("8")
        confirm = h.state()
        self.assertEqual(confirm["h"][0], "Confirm service")
        self.assertEqual(confirm["h"][2], "3/3")
        self.assertIn("Reminders arrive at 09:00 Tehran time", confirm["f"])
        # Odometer.
        h.tap("ekm")
        self.assertEqual(h.draft()["stage"], "in_km")
        h.send("abc")
        self.assertEqual(h.new_outbox[0]["method"], "sendRichMessage")
        h.send("128,450")
        self.assertEqual(h.draft()["km"], 128450)
        self.assertEqual(h.state()["h"][0], "Confirm service")
        # Cost and notes.
        h.tap("ecost")
        h.send("8500000")
        h.tap("enotes")
        h.send("  Gates belt + water pump  ")
        confirm = h.state()
        labels = [b["label"] for b in all_buttons(confirm)]
        self.assertIn("✓ Odometer", labels)
        self.assertIn("✓ Notes", labels)
        self.assertIn("✓ Cost", labels)
        text = state_texts(confirm)
        self.assertIn("128,450", text)
        self.assertIn("8,500,000", text)
        self.assertIn("Gates belt + water pump", text)
        # Going back keeps the extras, then forward again.
        h.tap("sback")
        self.assertEqual(h.state()["h"][0], "Reminder")
        h.tap("sm:8")
        h.tap("ok")
        self.assertEqual(h.state()["h"][0], "Saved")
        self.assertIn("Reminder at 09:00 Tehran time · in 7 months", state_texts(h.state()))
        row = h.services()[0]
        self.assertEqual((row["kind"], row["category"], row["name"]), ("other", "other", "Timing belt replacement"))
        self.assertEqual(row["serviced_on"], "2026-12-01")
        self.assertEqual((row["odometer"], row["cost"], row["notes"]), (128450, 8500000, "Gates belt + water pump"))
        self.assertEqual(date_of_timestamp(h.reminders()[0]["due_at"]), date(2027, 8, 1))

    def test_skip_button_edits_prompt_and_keeps_flow(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        h.tap("pick")
        h.tap("sk:1:oil")
        h.tap("sd:20261230")
        h.tap("sm:0")
        confirm = h.state()
        self.assertTrue(any(c[0] == "🔕" for c in confirm["c"]))
        self.assertNotIn("f", confirm)
        h.tap("ekm")
        self.assertEqual(h.new_outbox[2]["method"], "sendRichMessage")
        self.assertNotIn("reply_markup", h.new_outbox[2]["params"])
        wait = h.state()
        self.assertEqual([b["label"] for b in all_buttons(wait)], ["Skip", "Cancel"])
        self.assertIn("⏭️", state_texts(wait))
        self.assertRegex(state_actions(wait)[0], r"^p:[0-9a-f]{32}:skip$")
        self.assertRegex(state_actions(wait)[1], r"^p:[0-9a-f]{32}:cancel$")
        nonce = h.draft()["n"]
        # Glass Skip button inside the widget.
        out = h.tap(f"p:{nonce}:skip")
        self.assertEqual(out[0]["method"], "answerWidgetQuery")
        self.assertEqual(h.draft()["stage"], "confirm")
        self.assertIsNone(h.draft().get("km"))
        self.assertEqual(h.state()["h"][0], "Confirm service")
        # Skip pressed from a fallback inline button.
        h.tap("ecost")
        nonce = h.draft()["n"]
        prompt_msg = h.last_text
        out = h.press(f"p:{nonce}:skip", text_message=prompt_msg)
        self.assertEqual(out[0]["method"], "answerCallbackQuery")
        self.assertEqual(out[0]["params"]["text"], "Skipped")
        self.assertEqual(out[1]["method"], "editMessageText")
        self.assertEqual(out[1]["params"]["message_id"], prompt_msg)
        self.assertEqual(out[2]["method"], "editMessageWidgetData")
        self.assertIsNone(h.draft().get("cost"))
        self.assertEqual(h.draft()["stage"], "confirm")
        h.tap("ok")
        self.assertEqual(h.state()["h"][0], "Saved")
        self.assertEqual(h.reminders(), [])
        self.assertIsNone(h.services()[0]["odometer"])
        self.assertIsNone(h.services()[0]["cost"])

    def test_cancel_prompt_callback(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        h.tap("sk:1:oil")
        h.tap("sdin")
        prompt_msg = h.last_text
        nonce = h.draft()["n"]
        out = h.press(f"p:{nonce}:cancel", text_message=prompt_msg)
        self.assertEqual(out[0]["params"]["text"], "لغو شد")
        self.assertIn("editMessageText", h.methods(out))
        self.assertEqual(h.draft(), {})
        self.assertEqual(h.state()["h"][0], "گاراژ من")
        # Stale nonce is rejected with a toast and no state change.
        out = h.press(f"p:{nonce}:cancel", text_message=prompt_msg)
        self.assertEqual(out[0]["params"]["text"], "دکمهٔ منقضی")
        self.assertEqual(len(out), 1)

    def test_widget_cancel_button_on_wait_view(self):
        h = Harness()
        h.command("/start")
        h.tap("add_car")
        wait_state = h.state()
        cancel_action = wait_state["a"][0][1]
        self.assertEqual(wait_state["f"], "پاسخ را در چت زیر بنویسید ⬇️")
        h.tap(cancel_action)
        self.assertEqual(h.state()["h"][0], "بیایید گاراژ شما را راه بیندازیم")
        self.assertEqual(h.draft(), {})
        self.assertIsNone(h.last_answer("widget_query_id").get("data"))
        self.assertEqual(h.cars(), [])

    def test_persian_digits_and_jalali_date_input(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        h.tap("sk:1:coolant")
        h.tap("sdin")
        h.send("۱۴۰۵/۱۰/۰۹")
        months = h.state()
        self.assertEqual(months["h"][0], "یادآوری")
        self.assertEqual(h.draft()["date"], "2026-12-30")
        h.tap("smin")
        h.send("۱۲")
        confirm = h.state()
        self.assertIn("۹ دی ۱۴۰۶", state_texts(confirm))
        self.assertIn("۱۲ ماه", state_texts(confirm))
        h.tap("ok")
        row = h.services()[0]
        self.assertEqual(row["serviced_on"], "2026-12-30")
        self.assertEqual(date_of_timestamp(h.reminders()[0]["due_at"]), date(2027, 12, 30))

    def test_invalid_date_and_future_rejected(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        h.tap("pick")
        h.tap("sk:1:brake")
        h.tap("sdin")
        for bad in ("2027-01-05", "2026-13-40", "tomorrow!!", "1405/13/01", "1405-10-31"):
            h.send(bad)
            self.assertEqual(h.new_outbox[0]["method"], "sendRichMessage", bad)
            self.assertEqual(h.draft()["stage"], "in_date", bad)
        h.send("yesterday")
        self.assertEqual(h.draft()["date"], "2026-12-29")
        self.assertEqual(h.state()["h"][0], "Reminder")

    def test_quick_log_two_taps(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        h.tap("quick")
        quick = h.state()
        self.assertEqual(quick["h"][0], "Quick log")
        self.assertIn("qk:1:oil", state_actions(quick))
        self.assertIn("qk:1:inspection", state_actions(quick))
        self.assertNotIn("qk:1:other", state_actions(quick))
        h.tap("qk:1:inspection")
        self.assertEqual(h.state()["h"][0], "Saved")
        row = h.services()[0]
        self.assertEqual((row["category"], row["kind"]), ("inspection", "other"))
        self.assertEqual(row["serviced_on"], "2026-12-30")
        self.assertEqual(date_of_timestamp(h.reminders()[0]["due_at"]), date(2027, 12, 30))

    def test_quick_with_multiple_cars_picks_car_first(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        h.add_car("Samand EF7")
        h.tap("quick")
        pick = h.state()
        self.assertEqual(pick["h"][0], "Quick log")
        self.assertIn("quick:1", state_actions(pick))
        self.assertIn("quick:2", state_actions(pick))
        h.tap("quick:2")
        h.tap("qk:2:oil")
        self.assertEqual(h.services()[0]["car_id"], 2)
        self.assertEqual(h.state()["h"][1], "Oil change · Samand EF7")

    # ------------------------------------------------------------------ reminders

    def test_reminders_dashboard_detail_and_delete(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        h.tap("sk:1:oil")
        h.tap("sd:20261230")
        h.tap("sm:6")
        h.tap("ok")
        h.tap("reminders")
        rem_list = h.state()
        self.assertEqual(rem_list["h"][0], "یادآوری‌ها")
        self.assertEqual(len(rem_list["c"]), 1)
        self.assertIn("پژو ۲۰۶ · روغن موتور", rem_list["c"][0][1])
        service_id = h.services()[0]["id"]
        h.tap(f"rem:{service_id}")
        detail = h.state()
        self.assertEqual(detail["h"][0], "جزئیات یادآوری")
        self.assertIn(f"rdone:{service_id}", state_actions(detail))
        self.assertIn(f"rsnooze:{service_id}", state_actions(detail))
        h.tap(f"rdel:{service_id}")
        self.assertEqual(h.state()["h"][0], "حذف یادآوری؟")
        h.tap(f"rdel_yes:{service_id}")
        self.assertEqual(h.state()["h"][0], "یادآوری حذف شد")
        self.assertEqual(h.reminders(), [])
        self.assertEqual(len(h.services()), 1)
        self.assertEqual(h.draft(), {})

    def test_reminder_done_and_snooze(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        h.tap("sk:1:oil")
        h.tap("sd:20261230")
        h.tap("sm:6")
        h.tap("ok")
        service_id = h.services()[0]["id"]
        h.tap(f"rem:{service_id}")
        h.tap(f"rsnooze:{service_id}")
        snoozed = h.state()
        self.assertEqual(snoozed["h"][0], "به تعویق افتاد")
        row = h.reminders()[0]
        self.assertEqual(row["due_at"], reminder_timestamp(TODAY + timedelta(days=7)))
        self.assertEqual(date_of_timestamp(row["due_at"]), date(2027, 1, 6))
        self.assertIsNone(row["sent_at"])
        h.tap(f"rdone:{service_id}")
        self.assertEqual(h.state()["h"][0], "انجام شد")
        self.assertIsNotNone(h.reminders()[0]["done_at"])
        h.tap("reminders")
        self.assertEqual(h.state()["c"][0][1], "یادآوری فعالی ندارید")
        # Snoozing a done reminder is rejected.
        h.tap(f"rsnooze:{service_id}")
        self.assertEqual(h.state()["h"][0], "گاراژ من")
        self.assertEqual(h.last_answer("widget_query_id").get("data"), '{"e":"x"}')

    def test_reminder_cron_entries_and_widget_tap(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        h.tap("sk:1:oil")
        h.tap("sd:20261230")
        h.tap("sm:6")
        h.tap("ok")
        service_id = h.services()[0]["id"]
        h.db.execute("UPDATE reminders SET due_at = ?, retry_at = ?, sent_at = NULL", (h.now, h.now))
        h.db.commit()
        rows = h.db.execute(DUE_REMINDERS, (h.now,)).fetchall()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["language"], row["chat_id"]), ("fa", h.user_id))
        entry = reminder_entries(row, TODAY)[0]
        self.assertEqual(entry["method"], "sendWidget")
        self.assertEqual(entry["params"]["chat_id"], h.user_id)
        self.assertTrue(entry["params"]["allow_queries"])
        self.assertIn("پژو ۲۰۶", entry["params"]["caption"])
        state = json.loads(entry["params"]["chat_data"])
        self.assertEqual(state["l"], "fa")
        self.assertIn("روغن موتور", state["h"][1])
        self.assertIn(f"n:rdone:{service_id}", state_actions(state))
        self.assertIn(f"n:rsnooze:{service_id}", state_actions(state))
        self.assertTrue(any("روغن موتور" in str(cell) for cell in state["c"]))
        # Fallback is a rich message with styled inline buttons, then plain text.
        fb = entry["fallback"]
        self.assertEqual(fb["method"], "sendRichMessage")
        flat = [b for row_ in fb["params"]["reply_markup"]["inline_keyboard"] for b in row_]
        self.assertTrue(any(b["callback_data"] == f"n:rdone:{service_id}" and b.get("style") == "success" for b in flat))
        self.assertTrue(any(b["callback_data"] == f"n:rsnooze:{service_id}" for b in flat))
        self.assertEqual(fb["fallback"]["method"], "sendMessage")
        # Simulate delivery + tapping "Done" inside the notification widget.
        mid = h.register_widget(entry["params"])
        h.tap(f"n:rdone:{service_id}", widget=mid)
        self.assertEqual(h.state(mid)["h"][0], "انجام شد")
        self.assertIsNotNone(h.reminders()[0]["done_at"])
        self.assertEqual(h.db.execute(DUE_REMINDERS, (h.now,)).fetchall(), [])

    def test_reminder_fallback_callback_edits_notification(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("quick")
        h.tap("qk:1:oil")
        service_id = h.services()[0]["id"]
        h.db.execute("UPDATE reminders SET due_at = ?, retry_at = ?", (h.now, h.now))
        h.db.commit()
        row = h.db.execute(DUE_REMINDERS, (h.now,)).fetchone()
        entry = reminder_entries(row, TODAY)[0]
        msg_id = h.register_text(entry["fallback"])
        out = h.press(f"n:rsnooze:{service_id}", text_message=msg_id)
        self.assertEqual(out[0]["method"], "answerCallbackQuery")
        self.assertEqual(out[0]["params"]["text"], "به یک هفتهٔ بعد موکول شد")
        self.assertEqual(out[1]["method"], "editMessageText")
        self.assertEqual(out[1]["params"]["message_id"], msg_id)
        self.assertEqual(out[1]["params"]["reply_markup"], {"inline_keyboard": []})
        self.assertIn("به تعویق افتاد", out[1]["params"]["rich_message"]["html"])
        self.assertEqual(h.reminders()[0]["due_at"], reminder_timestamp(TODAY + timedelta(days=7)))

    def test_reminder_notification_localized_in_english(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        h.tap("quick")
        h.tap("qk:1:oil")
        h.db.execute("UPDATE reminders SET due_at = ?, retry_at = ?", (h.now, h.now))
        h.db.commit()
        row = h.db.execute(DUE_REMINDERS, (h.now,)).fetchone()
        entry = reminder_entries(row, TODAY)[0]
        state = json.loads(entry["params"]["chat_data"])
        self.assertEqual(state["h"][0], "Service reminder")
        self.assertEqual(entry["params"]["caption"], "🔔 Service reminder · Peugeot 206")
        self.assertIn("Change the engine oil", state["f"])
        self.assertFalse(entry["fallback"]["params"]["rich_message"]["is_rtl"])

    # ------------------------------------------------------------------ history

    def test_history_pagination_detail_and_delete(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        h.add_car("Peugeot 206")
        for _ in range(PAGE_SIZE + 1):
            h.tap("quick")
            h.tap("qk:1:oil")
        self.assertEqual(len(h.services()), PAGE_SIZE + 1)
        h.tap("car:1")
        h.tap("hist:1:0")
        page0 = h.state()
        self.assertEqual(page0["h"][0], "Service history")
        self.assertEqual(page0["h"][2], "1/2")
        self.assertEqual(len(page0["c"]), PAGE_SIZE)
        self.assertIn("hist:1:1", state_actions(page0))
        h.tap("hist:1:1")
        page1 = h.state()
        self.assertEqual(page1["h"][2], "2/2")
        self.assertEqual(len(page1["c"]), 1)
        self.assertIn("hist:1:0", state_actions(page1))
        record_id = h.services()[0]["id"]
        h.tap(f"rec:{record_id}")
        detail = h.state()
        self.assertEqual(detail["h"][0], "Oil change")
        self.assertIn(f"delr:{record_id}", state_actions(detail))
        h.tap(f"delr:{record_id}")
        self.assertEqual(h.state()["h"][0], "Delete service?")
        h.tap(f"delr_yes:{record_id}")
        self.assertEqual(h.state()["h"][0], "Service history")
        self.assertEqual(len(h.services()), PAGE_SIZE)
        newest = h.services()[-1]["id"]
        h.tap(f"rec:{newest}")
        h.tap(f"delr:{newest}")
        h.tap(f"delr_yes:{newest}")
        self.assertEqual(len(h.services()), PAGE_SIZE - 1)
        self.assertEqual(len(h.state()["c"]), PAGE_SIZE - 1)

    # ------------------------------------------------------------------ language, texts, security

    def test_language_switch_and_prompt(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("lang:en")
        state = h.state()
        self.assertEqual(state["l"], "en")
        self.assertEqual(state["h"][0], "My garage")
        self.assertIn("lang:fa", state_actions(state))
        self.assertIsNone(h.last_answer("widget_query_id").get("data"))
        self.assertEqual(h.db.execute("SELECT language FROM drivers").fetchone()[0], "en")
        h.command("/language")
        entry = h.new_outbox[0]
        self.assertEqual(entry["method"], "sendRichMessage")
        keyboard = entry["params"]["reply_markup"]["inline_keyboard"][0]
        self.assertEqual([b["callback_data"] for b in keyboard], ["lang:fa", "lang:en"])
        self.assertEqual(keyboard[1]["style"], "primary")
        msg_id = h.last_text
        out = h.press("lang:fa", text_message=msg_id)
        self.assertEqual(out[0]["method"], "answerCallbackQuery")
        self.assertEqual(out[0]["params"]["text"], "زبان تغییر کرد")
        self.assertEqual(h.state()["l"], "fa")
        self.assertEqual(h.state()["h"][0], "گاراژ من")

    def test_help_and_commands(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        out = h.command("/help")
        self.assertEqual(out[0]["method"], "sendRichMessage")
        self.assertIn("How it works", out[0]["params"]["rich_message"]["html"])
        self.assertEqual(out[0]["params"]["reply_markup"]["inline_keyboard"][0][0]["callback_data"], "home")
        out = h.command("/quick")
        self.assertEqual(out[0]["method"], "sendWidget")
        self.assertEqual(out[0]["params"]["reply_markup"], {"remove_keyboard": True})
        out = h.command("/doesnotexist")
        self.assertEqual(out[0]["method"], "sendRichMessage")

    def test_stray_text_and_non_text_messages(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        out = h.send("سلام!")
        self.assertEqual(out[0]["method"], "sendWidget")
        self.assertTrue(out[0]["params"]["caption"].startswith("از دکمه‌های بالا"))
        h.tap("pick")
        h.tap("sk:1:oil")
        out = h.send("whatever")
        self.assertEqual(out[0]["method"], "sendRichMessage")
        self.assertEqual(h.draft()["stage"], "date")
        out = h.send(None, photo=[{"file_id": "x"}])
        self.assertEqual(out[0]["method"], "sendRichMessage")

    def test_legacy_keyboard_labels_still_work(self):
        h = Harness(language_code="fa-IR")
        h.command("/start")
        h.send("ثبت خودرو")
        self.assertEqual(h.draft()["stage"], "in_car_name")
        self.assertIn("sendRichMessage", h.methods())
        self.assertEqual(h.new_outbox[0]["method"], "sendWidget")
        h.send("پژو ۲۰۶")
        h.send("ثبت سرویس")
        self.assertEqual(h.state()["h"][0], "نوع سرویس")
        h.send("سوابق سرویس")
        self.assertEqual(h.state()["h"][0], "خودروهای من")

    def test_security_scope_across_users(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("quick")
        h.tap("qk:1:oil")
        service_id = h.services()[0]["id"]
        other = Harness(user_id=2002, language_code="en-US", db=h.db)
        other.command("/start")
        self.assertEqual(other.state()["h"][0], "Let's get your garage started")
        for action in ("car:1", f"rec:{service_id}", f"rdone:{service_id}", "delc_yes:1", f"rdel_yes:{service_id}"):
            other.tap(action)
            self.assertEqual(other.state()["h"][0], "Let's get your garage started", action)
        self.assertIsNone(h.reminders()[0]["done_at"])
        self.assertEqual(len(h.cars()), 1)
        self.assertEqual(len(h.reminders()), 1)
        self.assertEqual(other.last_answer("widget_query_id").get("data"), '{"e":"x"}')

    def test_widget_query_from_foreign_chat_is_ignored(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        update = {
            "update_id": 99999,
            "widget_query": {
                "id": "777",
                "from": {"id": h.user_id, "first_name": "Test"},
                "chat": {"id": 55555, "type": "private"},
                "message_id": 1,
                "chat_instance": "x",
                "data": "home",
            },
        }
        out = asyncio.run(handle_update(h.wrapper, update, now=h.now))
        self.assertEqual([entry["method"] for entry in out], ["answerWidgetQuery"])
        self.assertEqual(out[0]["params"]["data"], '{"e":"x"}')

    def test_callback_query_fallback_path(self):
        h = Harness(language_code="en-US")
        h.command("/start")
        entry = h.new_outbox[0]
        self.assertEqual(entry["params"]["reply_markup"], {"remove_keyboard": True})
        fallback = entry["fallback"]
        self.assertEqual(fallback["method"], "sendRichMessage")
        kb = [b for row in fallback["params"]["reply_markup"]["inline_keyboard"] for b in row]
        self.assertIn("add_car", [b["callback_data"] for b in kb])
        self.assertEqual(kb[-1]["style"], "primary")
        text_kb = [b for row in fallback["fallback"]["params"]["reply_markup"]["inline_keyboard"] for b in row]
        self.assertIn("add_car", [b["callback_data"] for b in text_kb])
        text_msg = h.register_text(fallback["fallback"])
        out = h.press("add_car", text_message=text_msg)
        self.assertEqual(out[0]["method"], "answerCallbackQuery")
        self.assertEqual(h.draft()["stage"], "in_car_name")
        self.assertEqual(out[1]["method"], "sendWidget")
        self.assertEqual(out[2]["method"], "sendRichMessage")

    def test_legacy_rows_and_draft_compat(self):
        h = Harness()
        h.db.execute(
            "INSERT INTO drivers (chat_id, language, draft) VALUES (?, 'fa', ?)",
            (h.user_id, json.dumps({"step": "car_name"})),
        )
        h.db.execute("INSERT INTO cars (id, chat_id, name) VALUES (1, ?, 'پژو ۲۰۶')", (h.user_id,))
        h.db.execute(
            "INSERT INTO services (car_id, kind, name, serviced_on, odometer, notes) "
            "VALUES (1, 'oil', NULL, '2026-12-01', 120000, 'روغن')"
        )
        h.db.commit()
        h.command("/start")
        state = h.state()
        self.assertEqual(h.draft(), {})
        self.assertEqual(state["c"][0][2], "۱۲۰٬۰۰۰ کیلومتر · روغن موتور")
        h.tap("car:1")
        h.tap("hist:1:0")
        self.assertEqual(len(h.state()["c"]), 1)
        h.tap("rec:1")
        rec = h.state()
        self.assertEqual(rec["h"][0], "روغن موتور")
        self.assertIn("۱۲۰٬۰۰۰", state_texts(rec))

    def test_local_database_migration_adds_new_columns(self):
        import sqlite3
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite3"
            connection = sqlite3.connect(path)
            connection.row_factory = sqlite3.Row
            connection.executescript("""
                CREATE TABLE drivers (chat_id INTEGER PRIMARY KEY, language TEXT NOT NULL, draft TEXT);
                CREATE TABLE cars (id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, name TEXT NOT NULL);
                CREATE TABLE services (id INTEGER PRIMARY KEY, car_id INTEGER NOT NULL, kind TEXT NOT NULL,
                    name TEXT, serviced_on TEXT NOT NULL, odometer INTEGER, notes TEXT);
                CREATE TABLE reminders (service_id INTEGER PRIMARY KEY, due_at INTEGER NOT NULL,
                    retry_at INTEGER NOT NULL, sent_at INTEGER, failed_at INTEGER);
                INSERT INTO drivers VALUES (1, 'fa', NULL);
                INSERT INTO cars VALUES (1, 1, 'پژو ۲۰۶');
                INSERT INTO services VALUES (1, 1, 'oil', NULL, '2026-12-30', 1000, NULL);
                INSERT INTO reminders VALUES (1, 99, 99, NULL, NULL);
            """)
            connection.commit()
            connection.close()

            db = open_database(path)
            try:
                columns = {row["name"] for row in db.execute("PRAGMA table_info(services)")}
                self.assertTrue({"category", "cost"} <= columns)
                reminder_columns = {row["name"] for row in db.execute("PRAGMA table_info(reminders)")}
                self.assertIn("done_at", reminder_columns)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM meta").fetchone()[0], 0)
                # Old rows survive and new columns default to NULL.
                row = db.execute("SELECT kind, category, cost FROM services").fetchone()
                self.assertEqual((row["kind"], row["category"], row["cost"]), ("oil", None, None))
                db.execute(
                    "UPDATE reminders SET done_at = 1 WHERE service_id = 1"
                )
            finally:
                db.close()

    def test_callback_payloads_and_edit_fallbacks(self):
        h = Harness()
        h.command("/start")
        h.add_car("پژو ۲۰۶")
        h.tap("pick")
        h.tap("sk:1:oil")
        h.tap("sd:20261230")
        h.tap("sm:6")
        for state in h.widgets.values():
            kb = widget.fallback_keyboard(state["state"])
            for row in (kb or {}).get("inline_keyboard", []):
                for button in row:
                    self.assertLessEqual(len(button["callback_data"].encode()), 64, button)
                    self.assertIn(button.get("style"), (None, "primary", "success", "danger"))
        entry = widget.widget_edit_entry(1, 55, views.kinds_view("fa", {"id": 1, "name": "پژو ۲۰۶"}))
        self.assertEqual(entry["method"], "editMessageWidgetData")
        self.assertEqual(entry["fallback"]["method"], "sendWidget")
        self.assertEqual(entry["fallback"]["fallback"]["method"], "sendRichMessage")
        self.assertEqual(entry["fallback"]["fallback"]["fallback"]["method"], "sendMessage")
        self.assertIsNone(entry["fallback"]["fallback"]["fallback"]["fallback"])

    def test_update_receipt_and_unknown_updates(self):
        h = Harness()
        h.command("/start")
        self.assertEqual(asyncio.run(handle_update(h.wrapper, {"update_id": 5, "poll": {}}, now=h.now)), [])
        # A non-private chat is ignored without touching the database.
        out = h.execute({
            "update_id": 600,
            "message": {
                "message_id": 1, "from": {"id": 99, "first_name": "G"},
                "chat": {"id": -100123, "type": "group"}, "text": "/start",
            },
        })
        self.assertEqual(out, [])

    def test_worker_constants_match_reminders_schema(self):
        # The Worker's CLAIM query must not deliver reminders that are done.
        from car_tracker.reminders import CLAIM_REMINDER

        self.assertIn("done_at IS NULL", DUE_REMINDERS)
        self.assertIn("done_at IS NULL", CLAIM_REMINDER)


if __name__ == "__main__":
    unittest.main()
