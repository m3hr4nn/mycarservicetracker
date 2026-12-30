"""Bilingual copy (English / Persian), number formatting and text helpers."""

from .schedule import long_date, short_date

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
THOUSANDS = str.maketrans({",": "٬"})
_ARABIC_FIX = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "أ": "ا", "إ": "ا"})

# Words a user may type instead of pressing the buttons.
TODAY_WORDS = {"today", "امروز"}
YESTERDAY_WORDS = {"yesterday", "دیروز"}

MESSAGES = {
    "en": {
        "app_name": "Car Service Tracker",
        "garage": "My garage",
        "garage_empty": "Let's get your garage started",
        "welcome_sub": "Track every service and get reminded on time.",
        "home_sub": "{cars} · {reminders}",
        "car_word": "car",
        "car_word_plural": "cars",
        "reminder_word": "reminder",
        "reminder_word_plural": "reminders",
        "active": "active",
        "onboarding": [
            ("🚗", "Add your car", "Its name or model, e.g. Peugeot 206"),
            ("🔧", "Log services", "Oil, filters, brakes, inspection and more"),
            ("🔔", "Get reminders", "We message you here on Telegram when it's due"),
        ],
        "add_car": "Add a car",
        "add_car_short": "Add car",
        "log_service": "Log a service",
        "log_service_short": "Log service",
        "quick": "Quick log",
        "quick_short": "Quick",
        "reminders": "Reminders",
        "reminders_short": "Reminders",
        "cars": "My cars",
        "cars_short": "Cars",
        "back": "Back",
        "home": "Dashboard",
        "cancel": "Cancel",
        "history": "History",
        "rename": "Rename",
        "delete_car": "Delete car",
        "delete": "Delete",
        "confirm_delete": "Yes, delete",
        "done": "Done",
        "snooze": "In 1 week",
        "delete_reminder": "Delete reminder",
        "language_name": "English",
        "language_other": "فارسی",
        "language_other_code": "fa",
        "help_title": "How it works",
        "help_lines": [
            "<b>Dashboard</b> shows every car and its next reminder.",
            "Tap a car to see its reminders and history.",
            "<b>Log a service</b>: choose the car, the service and the date; the reminder is suggested for you.",
            "<b>Quick log</b>: save a common service for today in two taps.",
            "Open <b>Reminders</b> to mark one as done or snooze it for a week.",
        ],
        "help_commands": "Commands: /menu /quick /add /cars /reminders /language /cancel",
        "help_footer": "Dates are shown in your calendar and reminders arrive at 09:00 Tehran time.",
        "car_detail_sub": "{km}",
        "km_value": "{value} km",
        "km_unknown": "Odometer not recorded",
        "no_services_yet": "No services logged yet",
        "last_prefix": "Last: {service}",
        "no_reminder": "No reminder",
        "next_reminder": "Next: {service}",
        "more_reminders": "{n} more",
        "more_active_reminders": "{n} more active reminders.",
        "reminder_past_footnote": "⚠️ This reminder date has already passed, so it will be sent on the next check.",
        "cars_sub": "{n} {word}",
        "pick_car_sub": "Choose a car",
        "pick_car_title": "Log a service",
        "kind_title": "Service type",
        "kind_sub": "{car}",
        "step": "{i}/{n}",
        "date_title": "Service date",
        "date_sub": "{kind} · {car}",
        "date_today": "Today",
        "date_yesterday": "Yesterday",
        "date_other": "Another date…",
        "months_title": "Reminder",
        "months_sub": "{car}",
        "months_suggested": "{n} months later (suggested)",
        "months_short": "{n} mo",
        "months_suggested_badge": "Suggested",
        "months_card_service": "Service date: {date}",
        "months_card_suggested": "Suggested reminder: {date} ({rel})",
        "months_card_no_suggestion": "No suggested interval — pick any value.",
        "months_custom": "Custom months…",
        "months_none": "No reminder",
        "months_suggested_action": "{n} months later",
        "confirm_title": "Confirm service",
        "confirm_sub": "{car}",
        "confirm_date": "Service date: {date}",
        "confirm_reminder": "Reminder: {date} · {rel}",
        "confirm_no_reminder": "No reminder",
        "confirm_km": "Odometer: {value}",
        "confirm_notes": "Notes: {value}",
        "confirm_cost": "Cost: {value}",
        "confirm_km_chip": "Odometer",
        "confirm_notes_chip": "Notes",
        "confirm_cost_chip": "Cost",
        "confirm_back_chip": "Previous step",
        "confirm_save": "Save service",
        "saved_title": "Saved",
        "saved_with_reminder": "Reminder set for {date} at 09:00 Tehran time.",
        "saved_without_reminder": "Service saved without a reminder.",
        "new_service_action": "Another service",
        "car_action": "Car page",
        "wait_title": "{what}",
        "wait_hint": "Write your answer in the chat below ⬇️",
        "draft_summary": "{service} · {car}",
        "service_other": "Other service",
        "prompt_car_title": "Add a car",
        "prompt_car_lines": [
            "Send the car's name or model, e.g. <b>Peugeot 206</b>.",
            "Up to 40 characters.",
        ],
        "prompt_rename_title": "Rename car",
        "prompt_rename_lines": ["Send the new name, e.g. <b>Peugeot 207</b>."],
        "prompt_service_name_title": "Service name",
        "prompt_service_name_lines": [
            "Send a name for this service, e.g. <b>Timing belt replacement</b>.",
            "Up to 80 characters.",
        ],
        "prompt_date_title": "Service date",
        "prompt_date_lines": [
            "Send the date as <code>YYYY-MM-DD</code>, e.g. <code>2026-12-30</code>.",
            "You can also write <b>today</b> or <b>yesterday</b>. Future dates aren't accepted.",
        ],
        "prompt_months_title": "Reminder interval",
        "prompt_months_lines": [
            "How many months from now should I remind you?",
            "Send a number from 1 to 120, e.g. <code>8</code>.",
        ],
        "prompt_km_title": "Odometer",
        "prompt_km_lines": [
            "Send the current odometer reading in kilometres, e.g. <code>128450</code>."
        ],
        "prompt_cost_title": "Cost",
        "prompt_cost_lines": ["Send the cost as a number, e.g. <code>850000</code>."],
        "prompt_notes_title": "Notes",
        "prompt_notes_lines": [
            "Send a note about this service, e.g. <b>5W-30 oil from the dealer</b>.",
            "Up to 300 characters.",
        ],
        "prompt_skip": "Skip",
        "prompt_cancel": "Cancel",
        "invalid_number": "That doesn't look like a valid number. Please try again.",
        "invalid_date": (
            "That date isn't valid or is in the future. Example: <code>2026-12-30</code> "
            "(or <b>today</b> / <b>yesterday</b>)."
        ),
        "invalid_car_name": "The car name must be 1–40 characters.",
        "invalid_service_name": "The service name must be 1–80 characters.",
        "invalid_notes": "Notes can be up to 300 characters.",
        "invalid_months": "Enter a number from 1 to 120.",
        "expired": "This button is no longer valid. Use the latest message or /menu.",
        "expired_button": "That button has expired.",
        "stray_caption": "Use the buttons above or /menu",
        "toast_saved": "Saved ✓",
        "toast_done": "Marked as done ✓",
        "toast_snoozed": "Snoozed for 1 week",
        "toast_deleted": "Deleted",
        "toast_cancelled": "Cancelled",
        "toast_skipped": "Skipped",
        "toast_lang": "Language changed",
        "toast_expired": "Expired button",
        "reminders_sub_all": "{n} active {word}",
        "reminders_sub_car": "{car}",
        "reminders_empty_title": "No active reminders",
        "reminders_empty_sub": "Add a reminder when logging a service and it will show up here.",
        "reminder_due_line": "Due {date} · {rel}",
        "reminder_detail_title": "Reminder details",
        "reminder_service_line": "Service date: {date}",
        "reminder_due_label": "Due: {date}",
        "reminder_done_title": "Done",
        "reminder_done_sub": "{service} · {car}",
        "reminder_done_line": "Reminder closed.",
        "reminder_snoozed_title": "Snoozed",
        "reminder_snoozed_line": "Next reminder: {date} ({rel})",
        "reminder_deleted_title": "Reminder deleted",
        "reminder_deleted_line": "This reminder won't be sent again.",
        "reminder_confirm_title": "Delete reminder?",
        "reminder_confirm_sub": "{service} · {car}",
        "reminder_confirm_line": "The service stays in your history; only the reminder is removed.",
        "all_reminders": "All reminders",
        "history_title": "Service history",
        "history_sub": "{car}",
        "history_empty_title": "No services logged yet",
        "history_empty_sub": "Log the first service and it will appear here.",
        "history_page": "{i}/{n}",
        "previous_page": "Previous",
        "next_page": "Next",
        "record_notes_icon": "📝",
        "car_no_reminders": "No active reminders",
        "car_no_reminders_sub": "Set one together with your next service.",
        "due_short": "Due {date}",
        "saved_reminder_detail": "Reminder at 09:00 Tehran time · {rel}",
        "reminder_last_service": "Last service: {date}",
        "reminder_notify_title": "Service reminder",
        "hint_title": "Tip",
        "use_buttons_hint": "Use the buttons on that message to continue, or send /menu.",
        "invalid_title": "Invalid value",

        "record_title": "{service}",
        "record_sub": "{date}",
        "record_detail_title": "{service}",
        "record_detail_sub": "{car}",
        "record_date_label": "Service date: {date}",
        "record_km_label": "Odometer: {value}",
        "record_cost_label": "Cost: {value}",
        "record_notes_label": "Notes",
        "record_reminder_label": "Reminder: {date}",
        "record_no_reminder_label": "No reminder",
        "record_reminder_done": "Reminder done",
        "record_reminder_pending": "Reminder active",
        "record_reminder_failed": "Reminder not delivered",
        "back_to_history": "Back to history",
        "delete_service": "Delete service",
        "delete_car_title": "Delete car?",
        "delete_car_line": "All services and reminders of this car will be permanently deleted.",
        "delete_service_title": "Delete service?",
        "delete_service_line": "This service and its reminder will be permanently deleted.",
        "quick_title": "Quick log",
        "quick_sub": "{car} · today, with the default reminder",
        "quick_more": "More services…",
        "quick_pick_sub": "Choose a car · today, with the default reminder",
        "quick_card_action": "Logged on {date}",
        "reminder_caption": "🔔 Service reminder · {car}",
        "reminder_text": "{car} · {service}\n{action}\nLast service: {date}",
        "reminder_due_text": "Due: {date} ({rel})",
        "reminder_km_text": "Odometer at last service: {reading}",
        "due_today": "today",
        "due_tomorrow": "tomorrow",
        "due_in_days": "in {n} d",
        "due_in_days_long": "in {n} days",
        "due_yesterday": "1 d late",
        "due_days_ago": "{n} d late",
        "due_months": "in {n} months",
        "due_months_ago": "{n} months late",
        "reminder_time_footnote": "⏰ Reminders arrive at 09:00 Tehran time",
        "due_days_ago_long": "{n} days overdue",
        "today_word": "today",
        "tonight_word": "today",
    },
    "fa": {
        "app_name": "دفترچهٔ سرویس خودرو",
        "garage": "گاراژ من",
        "garage_empty": "بیایید گاراژ شما را راه بیندازیم",
        "welcome_sub": "سرویس‌های خودرو را ثبت کنید و سر وقت یادآوری بگیرید.",
        "home_sub": "{cars} · {reminders}",
        "car_word": "خودرو",
        "car_word_plural": "خودرو",
        "reminder_word": "یادآوری",
        "reminder_word_plural": "یادآوری",
        "active": "فعال",
        "onboarding": [
            ("🚗", "خودرو را اضافه کنید", "نام یا مدل آن، مثلاً پژو ۲۰۶"),
            ("🔧", "سرویس‌ها را ثبت کنید", "روغن، فیلتر، ترمز، معاینهٔ فنی و…"),
            ("🔔", "یادآوری بگیرید", "سر وقت همین‌جا در تلگرام خبرتان می‌کنیم"),
        ],
        "add_car": "افزودن خودرو",
        "add_car_short": "خودروی جدید",
        "log_service": "ثبت سرویس جدید",
        "log_service_short": "ثبت سرویس",
        "quick": "سرویس سریع",
        "quick_short": "سریع",
        "reminders": "یادآوری‌ها",
        "reminders_short": "یادآوری‌ها",
        "cars": "خودروهای من",
        "cars_short": "خودروها",
        "back": "بازگشت",
        "home": "داشبورد",
        "cancel": "انصراف",
        "history": "تاریخچه",
        "rename": "تغییر نام",
        "delete_car": "حذف خودرو",
        "delete": "حذف",
        "confirm_delete": "بله، حذف شود",
        "done": "انجام شد",
        "snooze": "۱ هفته بعد",
        "delete_reminder": "حذف یادآوری",
        "language_name": "English",
        "language_other": "English",
        "language_other_code": "en",
        "help_title": "راهنمای ربات",
        "help_lines": [
            "<b>داشبورد</b> همهٔ خودروها و یادآوری بعدی هر کدام را نشان می‌دهد.",
            "روی هر خودرو بزنید تا یادآوری‌ها و تاریخچه‌اش را ببینید.",
            "<b>ثبت سرویس</b>: خودرو، نوع سرویس و تاریخ را انتخاب کنید؛ یادآوری به‌طور پیشنهادی تنظیم می‌شود.",
            "<b>سرویس سریع</b>: سرویس‌های رایج را با دو لمس برای امروز ثبت کنید.",
            "در <b>یادآوری‌ها</b> می‌توانید هر مورد را «انجام شد» بزنید یا یک هفته به تعویق بیندازید.",
        ],
        "help_commands": "دستورها: /menu /quick /add /cars /reminders /language /cancel",
        "help_footer": "تاریخ‌ها شمسی نمایش داده می‌شوند و یادآوری‌ها ساعت ۹ صبح به وقت تهران ارسال می‌شوند.",
        "car_detail_sub": "{km}",
        "km_value": "{value} کیلومتر",
        "km_unknown": "کیلومترشمار ثبت نشده",
        "no_services_yet": "هنوز سرویسی ثبت نشده",
        "last_prefix": "آخرین: {service}",
        "no_reminder": "بدون یادآوری",
        "next_reminder": "بعدی: {service}",
        "more_reminders": "{n} مورد دیگر",
        "more_active_reminders": "{n} یادآوری دیگر هم فعال است.",
        "reminder_past_footnote": "⚠️ تاریخ این یادآوری گذشته است؛ در بررسی بعدی ارسال می‌شود.",
        "cars_sub": "{n} {word}",
        "pick_car_sub": "خودرو را انتخاب کنید",
        "pick_car_title": "ثبت سرویس",
        "kind_title": "نوع سرویس",
        "kind_sub": "{car}",
        "step": "{i} از {n}",
        "date_title": "تاریخ سرویس",
        "date_sub": "{kind} · {car}",
        "date_today": "امروز",
        "date_yesterday": "دیروز",
        "date_other": "تاریخ دیگر…",
        "months_title": "یادآوری",
        "months_sub": "{car}",
        "months_suggested": "{n} ماه بعد (پیشنهادی)",
        "months_short": "{n} ماه",
        "months_suggested_badge": "پیشنهادی",
        "months_card_service": "تاریخ سرویس: {date}",
        "months_card_suggested": "یادآوری پیشنهادی: {date} ({rel})",
        "months_card_no_suggestion": "فاصلهٔ پیشنهادی ندارد؛ خودتان انتخاب کنید.",
        "months_custom": "تعداد دلخواه ماه…",
        "months_none": "بدون یادآوری",
        "months_suggested_action": "{n} ماه بعد",
        "confirm_title": "تأیید سرویس",
        "confirm_sub": "{car}",
        "confirm_date": "تاریخ سرویس: {date}",
        "confirm_reminder": "یادآوری: {date} · {rel}",
        "confirm_no_reminder": "بدون یادآوری",
        "confirm_km": "کیلومترشمار: {value}",
        "confirm_notes": "یادداشت: {value}",
        "confirm_cost": "هزینه: {value}",
        "confirm_km_chip": "کیلومترشمار",
        "confirm_notes_chip": "یادداشت",
        "confirm_cost_chip": "هزینه",
        "confirm_back_chip": "مرحلهٔ قبل",
        "confirm_save": "ثبت سرویس",
        "saved_title": "ثبت شد",
        "saved_with_reminder": "یادآوری برای {date} ساعت ۹ صبح به وقت تهران تنظیم شد.",
        "saved_without_reminder": "سرویس بدون یادآوری ثبت شد.",
        "new_service_action": "سرویس دیگر",
        "car_action": "صفحهٔ خودرو",
        "wait_title": "{what}",
        "wait_hint": "پاسخ را در چت زیر بنویسید ⬇️",
        "draft_summary": "{service} · {car}",
        "service_other": "سرویس دیگر",
        "prompt_car_title": "افزودن خودرو",
        "prompt_car_lines": [
            "نام یا مدل خودرو را بنویسید؛ مثلاً <b>پژو ۲۰۶</b>.",
            "حداکثر ۴۰ نویسه.",
        ],
        "prompt_rename_title": "تغییر نام خودرو",
        "prompt_rename_lines": ["نام جدید را بنویسید؛ مثلاً <b>پژو ۲۰۷</b>."],
        "prompt_service_name_title": "نام سرویس",
        "prompt_service_name_lines": [
            "نام این سرویس را بنویسید؛ مثلاً <b>تعویض تسمه تایم</b>.",
            "حداکثر ۸۰ نویسه.",
        ],
        "prompt_date_title": "تاریخ سرویس",
        "prompt_date_lines": [
            "تاریخ را شمسی یا میلادی بنویسید؛ مثلاً <code>۱۴۰۵/۱۰/۰۹</code> یا <code>2026-12-30</code>.",
            "می‌توانید «امروز» یا «دیروز» هم بنویسید. تاریخ آینده پذیرفته نیست.",
        ],
        "prompt_months_title": "مدت یادآوری",
        "prompt_months_lines": [
            "چند ماه بعد یادآوری کنم؟",
            "عددی بین ۱ تا ۱۲۰ بنویسید؛ مثلاً <code>۸</code>.",
        ],
        "prompt_km_title": "کیلومترشمار",
        "prompt_km_lines": [
            "کارکرد فعلی خودرو را به کیلومتر بنویسید؛ مثلاً <code>۱۲۸۴۵۰</code>."
        ],
        "prompt_cost_title": "هزینه",
        "prompt_cost_lines": ["مبلغ هزینه را فقط به‌صورت عدد بنویسید؛ مثلاً <code>۸۵۰۰۰۰</code>."],
        "prompt_notes_title": "یادداشت",
        "prompt_notes_lines": [
            "یادداشت این سرویس را بنویسید؛ مثلاً <b>روغن ۵W-30 از نمایندگی</b>.",
            "حداکثر ۳۰۰ نویسه.",
        ],
        "prompt_skip": "رد کردن",
        "prompt_cancel": "انصراف",
        "invalid_number": "عدد معتبر نیست؛ لطفاً دوباره وارد کنید.",
        "invalid_date": (
            "این تاریخ معتبر نیست یا در آینده است. نمونهٔ درست: <code>۱۴۰۵/۱۰/۰۹</code> "
            "یا <code>2026-12-30</code> (یا «امروز» و «دیروز»)."
        ),
        "invalid_car_name": "نام خودرو باید بین ۱ تا ۴۰ نویسه باشد.",
        "invalid_service_name": "نام سرویس باید بین ۱ تا ۸۰ نویسه باشد.",
        "invalid_notes": "یادداشت می‌تواند حداکثر ۳۰۰ نویسه باشد.",
        "invalid_months": "عددی بین ۱ تا ۱۲۰ وارد کنید.",
        "expired": "این دکمه دیگر معتبر نیست. از آخرین پیام یا /menu استفاده کنید.",
        "expired_button": "این دکمه منقضی شده است.",
        "stray_caption": "از دکمه‌های بالا یا /menu استفاده کنید",
        "toast_saved": "ثبت شد ✓",
        "toast_done": "انجام شد ✓",
        "toast_snoozed": "به یک هفتهٔ بعد موکول شد",
        "toast_deleted": "حذف شد",
        "toast_cancelled": "لغو شد",
        "toast_skipped": "رد شد",
        "toast_lang": "زبان تغییر کرد",
        "toast_expired": "دکمهٔ منقضی",
        "reminders_sub_all": "{n} {word} فعال",
        "reminders_sub_car": "{car}",
        "reminders_empty_title": "یادآوری فعالی ندارید",
        "reminders_empty_sub": "وقتی سرویسی را با یادآوری ثبت کنید، اینجا نمایش داده می‌شود.",
        "reminder_due_line": "سررسید: {date} · {rel}",
        "reminder_detail_title": "جزئیات یادآوری",
        "reminder_service_line": "تاریخ سرویس: {date}",
        "reminder_due_label": "سررسید: {date}",
        "reminder_done_title": "انجام شد",
        "reminder_done_sub": "{service} · {car}",
        "reminder_done_line": "این یادآوری بسته شد.",
        "reminder_snoozed_title": "به تعویق افتاد",
        "reminder_snoozed_line": "یادآوری بعدی: {date} ({rel})",
        "reminder_deleted_title": "یادآوری حذف شد",
        "reminder_deleted_line": "این یادآوری دیگر ارسال نمی‌شود.",
        "reminder_confirm_title": "حذف یادآوری؟",
        "reminder_confirm_sub": "{service} · {car}",
        "reminder_confirm_line": "سرویس در تاریخچه می‌ماند و فقط یادآوری آن حذف می‌شود.",
        "all_reminders": "همهٔ یادآوری‌ها",
        "history_title": "تاریخچهٔ سرویس",
        "history_sub": "{car}",
        "history_empty_title": "هنوز سرویسی ثبت نشده",
        "history_empty_sub": "اولین سرویس را ثبت کنید تا اینجا نمایش داده شود.",
        "history_page": "{i}/{n}",
        "previous_page": "صفحهٔ قبل",
        "next_page": "صفحهٔ بعد",
        "record_notes_icon": "📝",
        "car_no_reminders": "یادآوری فعالی نیست",
        "car_no_reminders_sub": "همراه با سرویس بعدی، یادآوری هم تنظیم کنید.",
        "due_short": "سررسید: {date}",
        "saved_reminder_detail": "یادآوری ساعت ۹ صبح به وقت تهران · {rel}",
        "reminder_last_service": "آخرین سرویس: {date}",
        "reminder_notify_title": "یادآوری سرویس",
        "hint_title": "راهنما",
        "use_buttons_hint": "برای ادامه از دکمه‌های همان پیام استفاده کنید یا /menu را بزنید.",
        "invalid_title": "مقدار نامعتبر",

        "record_title": "{service}",
        "record_sub": "{date}",
        "record_detail_title": "{service}",
        "record_detail_sub": "{car}",
        "record_date_label": "تاریخ سرویس: {date}",
        "record_km_label": "کیلومترشمار: {value}",
        "record_cost_label": "هزینه: {value}",
        "record_notes_label": "یادداشت",
        "record_reminder_label": "یادآوری: {date}",
        "record_no_reminder_label": "بدون یادآوری",
        "record_reminder_done": "یادآوری انجام شد",
        "record_reminder_pending": "یادآوری فعال است",
        "record_reminder_failed": "یادآوری ارسال نشد",
        "back_to_history": "بازگشت به تاریخچه",
        "delete_service": "حذف سرویس",
        "delete_car_title": "حذف خودرو؟",
        "delete_car_line": "همهٔ سرویس‌ها و یادآوری‌های این خودرو برای همیشه حذف می‌شوند.",
        "delete_service_title": "حذف سرویس؟",
        "delete_service_line": "این سرویس و یادآوری آن برای همیشه حذف می‌شوند.",
        "quick_title": "سرویس سریع",
        "quick_sub": "{car} · تاریخ امروز، با یادآوری پیش‌فرض",
        "quick_more": "سرویس‌های دیگر…",
        "quick_pick_sub": "خودرو را انتخاب کنید · تاریخ امروز، با یادآوری پیش‌فرض",
        "quick_card_action": "ثبت برای {date}",
        "reminder_caption": "🔔 یادآوری سرویس · {car}",
        "reminder_text": "{car} · {service}\n{action}\nآخرین سرویس: {date}",
        "reminder_due_text": "سررسید: {date} ({rel})",
        "reminder_km_text": "کیلومترشمار در آخرین سرویس: {reading}",
        "due_today": "امروز",
        "due_tomorrow": "فردا",
        "due_in_days": "{n} روز دیگر",
        "due_in_days_long": "{n} روز دیگر",
        "due_yesterday": "۱ روز گذشته",
        "due_days_ago": "{n} روز گذشته",
        "due_months": "{n} ماه دیگر",
        "due_months_ago": "{n} ماه گذشته",
        "reminder_time_footnote": "⏰ یادآوری‌ها ساعت ۹ صبح به وقت تهران ارسال می‌شوند",
        "due_days_ago_long": "{n} روز گذشته",
        "today_word": "امروز",
        "tonight_word": "امروز",
    },
}


def tr(language, key, **values):
    entry = MESSAGES[language][key]
    if isinstance(entry, str):
        return entry.format(**values) if values else entry
    return entry


def fa_digits(value):
    return str(value).translate(PERSIAN_DIGITS)


def display_number(language, value):
    """Format a number for the given language (grouping + Persian digits)."""
    if isinstance(value, str):
        return value.translate(PERSIAN_DIGITS) if language == "fa" else value
    text = f"{int(value):,}"
    return text.translate(THOUSANDS).translate(PERSIAN_DIGITS) if language == "fa" else text


def num(language, value):
    return display_number(language, value)


def date_text(language, value, short=False):
    if short:
        return display_number(language, short_date(language, value))
    return display_number(language, long_date(language, value))


def number_text(language, value):
    """Localised number without grouping (for counts, days, months)."""
    return fa_digits(value) if language == "fa" else str(value)


def count_text(language, n, one, many):
    """English needs singular/plural; Persian nouns stay unchanged."""
    if language == "fa":
        return number_text(language, n)
    return f"{n} {one if n == 1 else many}"


def normalize(text):
    """Normalise text for matching (Arabic letters, ZWNJ, case, spaces)."""
    text = text.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")
    text = text.translate(_ARABIC_FIX)
    return " ".join(text.split()).lower()


def ascii_digits(text):
    return text.translate(DIGITS)


def parse_uint(text, max_value=1_000_000_000_000):
    """Parse a non-negative integer typed with Persian digits or separators."""
    cleaned = ascii_digits(text).replace("٬", "").replace(",", "").replace("_", "")
    cleaned = cleaned.replace(" ", "").replace("\u200c", "").strip()
    if not cleaned.isdigit() or len(cleaned) > 15:
        return None
    value = int(cleaned)
    return value if value <= max_value else None


def clean_text(text, max_length):
    """Collapse whitespace and enforce a length limit; None when invalid."""
    value = " ".join(text.split())
    if not value or len(value) > max_length:
        return None
    return value
