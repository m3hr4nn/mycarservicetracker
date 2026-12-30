"""Screen builders: turn database rows into widget states (glass UI) and copy."""

from datetime import date, timedelta

from .catalog import COMMON_MONTHS, KINDS, QUICK_KINDS, kind_lookup
from .messages import date_text, num, number_text, tr
from .schedule import days_until, reminder_date
from .widget import (
    TONE_DANGER,
    TONE_PRIMARY,
    TONE_SUCCESS,
    _rich_from_parts,
    build_screen,
    rich_notice,
    widget_entry,
)

STEP_TOTAL = 3


def t(language, key, **values):
    return tr(language, key, **values)


def clamp_text(text, limit=70):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def count_phrase(language, count, one_key, many_key):
    word = t(language, one_key if count == 1 else many_key)
    return f"{number_text(language, count)} {word}"


def step_text(language, index):
    return t(language, "step", i=number_text(language, index), n=number_text(language, STEP_TOTAL))


def language_toggle(language):
    """Grid chip that switches to the other language."""
    if language == "fa":
        return (t("fa", "language_name"), "lang:en", 0, "🌐")
    return (t("en", "language_other"), "lang:fa", 0, "🌐")


def due_tone(due_on, today):
    days = days_until(today, due_on)
    if days < 0:
        return 2
    if days <= 14:
        return 1
    return 0


def due_badge(language, due_on, today, show_date=True):
    """Short status pill: today / in 5 d / 3 d late.

    Reminders further than 30 days away show a short date when ``show_date`` is
    true (dashboard cards); cards that already print the date pass False and get
    an empty pill instead.
    """
    days = days_until(today, due_on)
    if days == 0:
        text = t(language, "due_today")
    elif days == 1:
        text = t(language, "due_tomorrow")
    elif 1 < days <= 30:
        text = t(language, "due_in_days", n=number_text(language, days))
    elif days == -1:
        text = t(language, "due_yesterday")
    elif -30 <= days < 0:
        text = t(language, "due_days_ago", n=number_text(language, -days))
    elif show_date:
        text = date_text(language, due_on, short=True)
    else:
        text = ""
    return text, due_tone(due_on, today) if text else 0


def due_relative(language, due_on, today):
    """Full relative phrase; stretches beyond two months are said in months."""
    days = days_until(today, due_on)
    if days == 0:
        return t(language, "due_today")
    if days == 1:
        return t(language, "due_tomorrow")
    if days >= 60:
        months = max(1, round(days / 30.4375))
        return t(language, "due_months", n=number_text(language, months))
    if days > 1:
        return t(language, "due_in_days_long", n=number_text(language, days))
    if days == -1:
        return t(language, "due_yesterday")
    if days <= -60:
        months = max(1, round(-days / 30.4375))
        return t(language, "due_months_ago", n=number_text(language, months))
    return t(language, "due_days_ago_long", n=number_text(language, -days))


def draft_date(draft):
    return date.fromisoformat(draft["date"])


def draft_label(language, draft):
    if draft.get("name"):
        return draft["name"]
    if draft.get("kind"):
        return kind_lookup(draft["kind"]).label(language)
    return ""


def _car_line(language, info):
    parts = []
    if info.get("odometer") is not None:
        parts.append(t(language, "km_value", value=num(language, info["odometer"])))
    if info.get("last_label"):
        parts.append(clamp_text(info["last_label"], 26))
    return " · ".join(parts) if parts else t(language, "no_services_yet")


def _car_card(language, car, info, today, action=None):
    badge, tone = ("", 0)
    if info.get("due_on"):
        badge, tone = due_badge(language, info["due_on"], today)
        badge = "🔔 " + badge
    return ("🚗", car["name"], _car_line(language, info), badge, tone, action or f"car:{car['id']}")


# --------------------------------------------------------------------------- home


def home_view(language, cars, summary, today, caption=None):
    """``cars``: [{id, name}]; ``summary``: car_id -> {odometer, last_label,
    due_on, reminder_count}."""
    has_cars = bool(cars)
    reminders_total = sum(item.get("reminder_count", 0) for item in summary.values())
    cars_phrase = count_phrase(language, len(cars), "car_word", "car_word_plural")
    if caption is None:
        if has_cars:
            caption = f"🏠 {t(language, 'garage')} · {cars_phrase}"
        else:
            caption = f"🚗 {t(language, 'app_name')}"

    if has_cars:
        head_sub = t(
            language,
            "home_sub",
            cars=cars_phrase,
            reminders=count_phrase(language, reminders_total, "reminder_word", "reminder_word_plural")
            + " "
            + t(language, "active"),
        )
        head = (t(language, "garage"), head_sub)
        home_limit = 3
        cards = [
            _car_card(language, car, summary.get(car["id"], {}), today)
            for car in cars[:home_limit]
        ]
        grid = [
            (t(language, "quick_short"), "quick", 0, "⚡"),
            (t(language, "reminders_short"), "reminders", 0, "🔔"),
        ]
        if len(cars) > home_limit:
            grid.append((t(language, "cars_short"), "cars", 0, "🚗"))
        grid.append((t(language, "add_car_short"), "add_car", 0, "➕"))
        grid.append(language_toggle(language))
        actions = [(t(language, "log_service"), "pick", TONE_PRIMARY, "🔧")]
    else:
        head = (t(language, "garage_empty"), t(language, "welcome_sub"))
        cards = [
            (icon, title, sub, "", 0, "") for icon, title, sub in t(language, "onboarding")
        ]
        grid = [language_toggle(language)]
        actions = [(t(language, "add_car"), "add_car", TONE_PRIMARY, "➕")]
    return build_screen(language, caption=caption, head=head, cards=cards, grid=grid, actions=actions)


def _pager_grid(language, prefix, page, pages):
    if pages <= 1:
        return []
    grid = []
    if page > 0:
        grid.append((t(language, "previous_page"), f"{prefix}:{page - 1}", 0, ""))
    if page + 1 < pages:
        grid.append((t(language, "next_page"), f"{prefix}:{page + 1}", 0, ""))
    return grid


def _page_step(language, page, pages):
    if pages <= 1:
        return ""
    return t(language, "history_page", i=number_text(language, page + 1), n=number_text(language, pages))


def cars_view(language, cars, summary, today, page=0, pages=1, total_count=None):
    cards = [_car_card(language, car, summary.get(car["id"], {}), today) for car in cars]
    total = total_count if total_count is not None else len(cars)
    phrase = count_phrase(language, total, "car_word", "car_word_plural")
    step = _page_step(language, page, pages)
    return build_screen(
        language,
        caption=f"🚗 {t(language, 'cars')} · {phrase}" + (f" · {step}" if step else ""),
        head=(t(language, "cars"), phrase, step),
        cards=cards,
        grid=_pager_grid(language, "cars", page, pages),
        actions=[
            (t(language, "add_car"), "add_car", TONE_PRIMARY, "➕"),
            (t(language, "back"), "home", 0, "↩️"),
        ],
    )


def car_view(language, car, km, reminders, today):
    sub = (
        t(language, "km_value", value=num(language, km))
        if km is not None
        else t(language, "km_unknown")
    )
    cards = []
    for item in reminders[:2]:
        badge, tone = due_badge(language, item["due_on"], today, show_date=False)
        cards.append((
            item["icon"],
            item["label"],
            t(language, "reminder_due_label", date=date_text(language, item["due_on"])),
            badge,
            tone,
            f"rem:{item['service_id']}",
        ))
    if len(reminders) > 2:
        cards.append((
            "🔔",
            t(language, "more_reminders", n=number_text(language, len(reminders) - 2)),
            t(language, "all_reminders"),
            "",
            0,
            f"carrem:{car['id']}",
        ))
    if not reminders:
        cards.append((
            "🔕", t(language, "car_no_reminders"), t(language, "car_no_reminders_sub"), "", 0, ""
        ))
    grid = [
        (t(language, "quick_short"), f"quick:{car['id']}", 0, "⚡"),
        (t(language, "history"), f"hist:{car['id']}:0", 0, "📋"),
        (t(language, "reminders_short"), f"carrem:{car['id']}", 0, "🔔"),
        (t(language, "rename"), f"ren:{car['id']}", 0, "✏️"),
        (t(language, "delete_car"), f"delc:{car['id']}", 0, "🗑️"),
        (t(language, "back"), "home", 0, "↩️"),
    ]
    return build_screen(
        language,
        caption=f"🚗 {car['name']}",
        head=(car["name"], sub),
        cards=cards,
        grid=grid,
        actions=[(t(language, "log_service"), f"svc:{car['id']}", TONE_PRIMARY, "🔧")],
    )


# --------------------------------------------------------------------------- service flow


def pick_car_view(language, cars, summary, today, quick=False, page=0, pages=1):
    cards = []
    for car in cars:
        info = summary.get(car["id"], {})
        action = f"quick:{car['id']}" if quick else f"svc:{car['id']}"
        cards.append(("🚗", car["name"], _car_line(language, info), "", 0, action))
    if quick:
        title, sub = t(language, "quick_title"), t(language, "quick_pick_sub")
        caption = f"⚡ {title}"
        prefix = "qpick"
    else:
        title, sub = t(language, "pick_car_title"), t(language, "pick_car_sub")
        caption = f"🔧 {title}"
        prefix = "pick"
    step = _page_step(language, page, pages)
    return build_screen(
        language,
        caption=caption + (f" · {step}" if step else ""),
        head=(title, sub, step),
        cards=cards,
        grid=_pager_grid(language, prefix, page, pages),
        actions=[(t(language, "back"), "home", 0, "↩️")],
    )


def kinds_view(language, car):
    grid = [
        (kind.label(language), f"sk:{car['id']}:{kind.code}", 0, kind.icon) for kind in KINDS
    ]
    return build_screen(
        language,
        caption=f"🔧 {t(language, 'kind_title')} · {car['name']}",
        head=(t(language, "kind_title"), car["name"], step_text(language, 1)),
        grid=grid,
        actions=[(t(language, "back"), f"car:{car['id']}", 0, "↩️")],
    )


def quick_view(language, car):
    grid = [
        (kind.label(language), f"qk:{car['id']}:{kind.code}", 0, kind.icon) for kind in QUICK_KINDS
    ]
    grid.append((t(language, "quick_more"), f"svc:{car['id']}", 0, "🧰"))
    grid.append((t(language, "back"), f"car:{car['id']}", 0, "↩️"))
    return build_screen(
        language,
        caption=f"⚡ {t(language, 'quick_title')} · {car['name']}",
        head=(t(language, "quick_title"), t(language, "quick_sub", car=car["name"])),
        grid=grid,
    )


def _service_card(language, draft, car):
    kind = kind_lookup(draft["kind"])
    return (kind.icon, draft_label(language, draft), car["name"], "", 0, "")


def date_view(language, draft, car, today):
    yesterday = today - timedelta(days=1)
    actions = [
        (t(language, "date_today"), f"sd:{today.strftime('%Y%m%d')}", TONE_PRIMARY, "📅"),
        (t(language, "date_yesterday"), f"sd:{yesterday.strftime('%Y%m%d')}", 0, "🕘"),
        (t(language, "date_other"), "sdin", 0, "✍️"),
        (t(language, "back"), f"svc:{car['id']}", 0, "↩️"),
    ]
    return build_screen(
        language,
        caption=f"📅 {t(language, 'date_title')} · {draft_label(language, draft)}",
        head=(
            t(language, "date_title"),
            t(language, "date_sub", kind=draft_label(language, draft), car=car["name"]),
            step_text(language, 2),
        ),
        cards=[_service_card(language, draft, car)],
        actions=actions,
    )


def months_view(language, draft, car, today):
    kind = kind_lookup(draft["kind"])
    service_day = draft_date(draft)
    suggested = kind.months
    cards = [
        (
            kind.icon,
            draft_label(language, draft),
            t(language, "months_card_service", date=date_text(language, service_day)),
            "",
            0,
            "",
        )
    ]
    if suggested:
        due = reminder_date(service_day, suggested)
        cards.append((
            "🔔",
            t(
                language,
                "months_card_suggested",
                date=date_text(language, due),
                rel=due_relative(language, due, today),
            ),
            "",
            t(language, "months_short", n=number_text(language, suggested)),
            0,
            "",
        ))
    grid = []
    for months in COMMON_MONTHS:
        if months == suggested:
            continue
        grid.append((
            t(language, "months_short", n=number_text(language, months)), f"sm:{months}", 0, "⏱️"
        ))
    grid.append((t(language, "months_custom"), "smin", 0, "✍️"))
    grid.append((t(language, "months_none"), "sm:0", 0, "🔕"))
    actions = []
    foot = None
    if suggested:
        actions.append((
            t(language, "months_suggested_action", n=number_text(language, suggested)),
            f"sm:{suggested}",
            TONE_PRIMARY,
            "⏰",
        ))
        if reminder_date(service_day, suggested) <= today:
            foot = t(language, "reminder_past_footnote")
    actions.append((t(language, "back"), "sback", 0, "↩️"))
    return build_screen(
        language,
        caption=f"🔔 {t(language, 'months_title')} · {draft_label(language, draft)}",
        head=(t(language, "months_title"), car["name"], step_text(language, 3)),
        cards=cards,
        grid=grid,
        actions=actions,
        foot=foot,
    )


def confirm_view(language, draft, car, today):
    kind = kind_lookup(draft["kind"])
    service_day = draft_date(draft)
    months = draft.get("months")
    cards = [
        (
            kind.icon,
            draft_label(language, draft),
            t(language, "confirm_date", date=date_text(language, service_day)),
            "",
            0,
            "",
        )
    ]
    if months:
        due = reminder_date(service_day, months)
        cards.append((
            "🔔",
            t(
                language,
                "confirm_reminder",
                date=date_text(language, due),
                rel=due_relative(language, due, today),
            ),
            "",
            t(language, "months_short", n=number_text(language, months)),
            0,
            "",
        ))
    else:
        cards.append(("🔕", t(language, "confirm_no_reminder"), "", "", 0, ""))
    extras = []
    if draft.get("km") is not None:
        extras.append(t(language, "confirm_km", value=num(language, draft["km"])))
    if draft.get("cost") is not None:
        extras.append(t(language, "confirm_cost", value=num(language, draft["cost"])))
    if draft.get("notes"):
        extras.append(t(language, "confirm_notes", value=clamp_text(draft["notes"], 60)))
    if extras:
        cards.append(("🧾", extras[0], " · ".join(extras[1:]), "", 0, ""))
    grid = [
        (
            ("✓ " if draft.get("km") is not None else "") + t(language, "confirm_km_chip"),
            "ekm",
            0,
            "🛣️",
        ),
        (
            ("✓ " if draft.get("notes") else "") + t(language, "confirm_notes_chip"),
            "enotes",
            0,
            "📝",
        ),
        (
            ("✓ " if draft.get("cost") is not None else "") + t(language, "confirm_cost_chip"),
            "ecost",
            0,
            "💰",
        ),
        (t(language, "confirm_back_chip"), "sback", 0, "↩️"),
    ]
    actions = [
        (t(language, "confirm_save"), "ok", TONE_SUCCESS, "✓"),
        (t(language, "cancel"), "cancel", 0, "✖"),
    ]
    foot = None
    if months:
        if reminder_date(service_day, months) <= today:
            foot = t(language, "reminder_past_footnote")
        else:
            foot = t(language, "reminder_time_footnote")
    return build_screen(
        language,
        caption=f"✅ {t(language, 'confirm_title')} · {draft_label(language, draft)}",
        head=(t(language, "confirm_title"), car["name"], step_text(language, 3)),
        cards=cards,
        grid=grid,
        actions=actions,
        foot=foot,
    )


def wait_view(language, what, nonce, *, sub="", card=None, hint=None, skip=False):
    """Glass waiting card shown while the bot expects a typed answer.

    Controls live here (not on the prompt message) so nothing goes stale after
    the answer arrives.
    """
    if skip:
        grid = [
            (t(language, "prompt_skip"), f"p:{nonce}:skip", 0, "⏭️"),
            (t(language, "prompt_cancel"), f"p:{nonce}:cancel", 0, "✖"),
        ]
        actions = ()
    else:
        grid = ()
        actions = [(t(language, "prompt_cancel"), f"p:{nonce}:cancel", 0, "✖")]
    return build_screen(
        language,
        caption=f"⏳ {what}" + (f" · {sub}" if sub else ""),
        head=(what, sub),
        cards=[card] if card else [],
        grid=grid,
        actions=actions,
        foot=hint or t(language, "wait_hint"),
    )


def done_view(language, draft, car, today):
    kind = kind_lookup(draft["kind"])
    service_day = draft_date(draft)
    months = draft.get("months") or 0
    cards = [
        (
            kind.icon,
            draft_label(language, draft),
            t(language, "confirm_date", date=date_text(language, service_day)),
            "",
            0,
            "",
        )
    ]
    if months:
        due = reminder_date(service_day, months)
        cards.append((
            "🔔",
            date_text(language, due),
            t(language, "saved_reminder_detail", rel=due_relative(language, due, today)),
            "",
            0,
            "",
        ))
    else:
        cards.append(("🔕", t(language, "saved_without_reminder"), "", "", 0, ""))
    return build_screen(
        language,
        caption=f"✅ {t(language, 'saved_title')} · {draft_label(language, draft)}",
        head=(t(language, "saved_title"), draft_label(language, draft) + " · " + car["name"]),
        cards=cards,
        grid=[
            (t(language, "new_service_action"), f"svc:{car['id']}", 0, "🔧"),
            (t(language, "car_action"), f"car:{car['id']}", 0, "🚗"),
        ],
        actions=[(t(language, "home"), "home", TONE_PRIMARY, "🏠")],
    )


# --------------------------------------------------------------------------- reminders


def reminders_view(
    language, items, today, *, title=None, sub=None, back_action="home",
    back_label=None, caption=None, show_all_chip=False,
):
    """``items``: [{service_id, car_id, car_name, label, icon, due_on}]"""
    title = title or t(language, "reminders")
    if sub is None:
        sub = t(
            language,
            "reminders_sub_all",
            n=number_text(language, len(items)),
            word=t(language, "reminder_word_plural"),
        )
    back_label = back_label or t(language, "back")
    if caption is None:
        caption = f"🔔 {title} · {number_text(language, len(items))}"
    cards = []
    visible = 4 if len(items) > 5 else 5
    for item in items[:visible]:
        badge, tone = due_badge(language, item["due_on"], today, show_date=False)
        cards.append((
            item["icon"],
            clamp_text(f"{item['car_name']} · {item['label']}", 44),
            t(language, "due_short", date=date_text(language, item["due_on"])),
            badge,
            tone,
            f"rem:{item['service_id']}",
        ))
    if len(items) > visible:
        cards.append((
            "🔔",
            t(language, "more_active_reminders", n=number_text(language, len(items) - visible)),
            "",
            "",
            0,
            "",
        ))
    if not cards:
        cards.append((
            "🔔", t(language, "reminders_empty_title"), t(language, "reminders_empty_sub"), "", 0, ""
        ))
    grid = [(t(language, "all_reminders"), "reminders", 0, "🔔")] if show_all_chip else []
    actions = []
    if not items:
        actions.append((t(language, "log_service"), "pick", TONE_PRIMARY, "🔧"))
    actions.append((back_label, back_action, 0, "↩️"))
    return build_screen(
        language,
        caption=caption,
        head=(title, sub),
        cards=cards,
        grid=grid,
        actions=actions,
    )


def _reminder_cards(language, rem, today):
    badge, tone = due_badge(language, rem["due_on"], today, show_date=False)
    service_line = t(language, "reminder_service_line", date=date_text(language, rem["serviced_on"]))
    if rem.get("odometer") is not None:
        service_line += " · " + t(language, "km_value", value=num(language, rem["odometer"]))
    return [
        (rem["icon"], rem["label"], service_line, "", 0, ""),
        (
            "🔔",
            t(language, "reminder_due_label", date=date_text(language, rem["due_on"])),
            "",
            badge,
            tone,
            "",
        ),
    ]


def reminder_detail_view(language, rem, today):
    return build_screen(
        language,
        caption=f"🔔 {rem['label']} · {rem['car_name']}",
        head=(t(language, "reminder_detail_title"), rem["car_name"]),
        cards=_reminder_cards(language, rem, today),
        grid=[
            (t(language, "snooze"), f"rsnooze:{rem['service_id']}", 0, "⏰"),
            (t(language, "delete_reminder"), f"rdel:{rem['service_id']}", 0, "🗑️"),
            (t(language, "back"), "reminders", 0, "↩️"),
        ],
        actions=[(t(language, "done"), f"rdone:{rem['service_id']}", TONE_SUCCESS, "✓")],
    )


def reminder_confirm_delete_view(language, rem, today):
    return build_screen(
        language,
        caption=f"🗑️ {t(language, 'reminder_confirm_title')} · {rem['label']}",
        head=(
            t(language, "reminder_confirm_title"),
            t(language, "reminder_confirm_sub", service=rem["label"], car=rem["car_name"]),
        ),
        cards=[("🗑️", rem["label"], t(language, "reminder_confirm_line"), "", 0, "")],
        actions=[
            (t(language, "confirm_delete"), f"rdel_yes:{rem['service_id']}", TONE_DANGER, "🗑️"),
            (t(language, "cancel"), f"rem:{rem['service_id']}", 0, "↩️"),
        ],
    )


def reminder_status_view(language, status, rem, today, new_due=None):
    """Result screens after done / snooze / delete."""
    if status == "done":
        head_title = t(language, "reminder_done_title")
        cards = [("✅", rem["label"], t(language, "reminder_done_line"), "", 0, "")]
        actions = [
            (t(language, "reminders"), "reminders", TONE_PRIMARY, "🔔"),
            (t(language, "home"), "home", 0, "🏠"),
        ]
    elif status == "snoozed":
        head_title = t(language, "reminder_snoozed_title")
        cards = [(
            "⏰",
            rem["label"],
            t(
                language,
                "reminder_snoozed_line",
                date=date_text(language, new_due),
                rel=due_relative(language, new_due, today),
            ),
            "",
            0,
            "",
        )]
        actions = [
            (t(language, "done"), f"rdone:{rem['service_id']}", TONE_SUCCESS, "✓"),
            (t(language, "reminders"), "reminders", 0, "🔔"),
        ]
    else:
        head_title = t(language, "reminder_deleted_title")
        cards = [("🗑️", rem["label"], t(language, "reminder_deleted_line"), "", 0, "")]
        actions = [
            (t(language, "reminders"), "reminders", TONE_PRIMARY, "🔔"),
            (t(language, "home"), "home", 0, "🏠"),
        ]
    return build_screen(
        language,
        caption=f"🔔 {head_title} · {rem['label']}",
        head=(head_title, f"{rem['label']} · {rem['car_name']}"),
        cards=cards,
        actions=actions,
    )


def reminder_notification(language, rem, today):
    """Widget screen for a due reminder (cron / local runner)."""
    kind = kind_lookup(rem["kind"])
    return build_screen(
        language,
        caption=t(language, "reminder_caption", car=rem["car_name"]),
        head=(t(language, "reminder_notify_title"), f"{rem['car_name']} · {rem['label']}"),
        cards=_reminder_cards(language, rem, today),
        grid=[(t(language, "snooze"), f"n:rsnooze:{rem['service_id']}", 0, "⏰")],
        actions=[(t(language, "done"), f"n:rdone:{rem['service_id']}", TONE_SUCCESS, "✓")],
        foot=kind.advice(language),
    )


def reminder_notification_entries(chat_id, rem, today):
    """Outbox entry for a due reminder: glass widget + rich/plain fallback."""
    return [widget_entry(chat_id, reminder_notification(rem["language"], rem, today))]


# --------------------------------------------------------------------------- history


def history_view(language, car, records, page, total_count):
    from .bot import PAGE_SIZE

    pages = max(1, (total_count + PAGE_SIZE - 1) // PAGE_SIZE)
    cards = []
    for record in records:
        parts = [date_text(language, record["serviced_on"])]
        if record.get("odometer") is not None:
            parts.append(t(language, "km_value", value=num(language, record["odometer"])))
        if record.get("cost") is not None:
            parts.append(num(language, record["cost"]))
        if record.get("notes"):
            parts.append(t(language, "record_notes_icon"))
        cards.append((record["icon"], record["label"], " · ".join(parts), "", 0, f"rec:{record['id']}"))
    if not cards:
        return build_screen(
            language,
            caption=f"📋 {t(language, 'history_title')} · {car['name']}",
            head=(t(language, "history_title"), car["name"]),
            cards=[("📋", t(language, "history_empty_title"), t(language, "history_empty_sub"), "", 0, "")],
            actions=[
                (t(language, "log_service"), f"svc:{car['id']}", TONE_PRIMARY, "🔧"),
                (t(language, "back"), f"car:{car['id']}", 0, "↩️"),
            ],
        )
    grid = []
    if page > 0:
        grid.append((t(language, "previous_page"), f"hist:{car['id']}:{page - 1}", 0, ""))
    if page + 1 < pages:
        grid.append((t(language, "next_page"), f"hist:{car['id']}:{page + 1}", 0, ""))
    step = (
        t(language, "history_page", i=number_text(language, page + 1), n=number_text(language, pages))
        if pages > 1
        else ""
    )
    return build_screen(
        language,
        caption=f"📋 {t(language, 'history_title')} · {car['name']}" + (f" · {step}" if step else ""),
        head=(t(language, "history_title"), car["name"], step),
        cards=cards,
        grid=grid,
        actions=[(t(language, "back"), f"car:{car['id']}", 0, "↩️")],
    )


def record_view(language, record, car, reminder, today):
    cards = [
        (
            record["icon"],
            clamp_text(record["label"], 44),
            t(language, "record_date_label", date=date_text(language, record["serviced_on"])),
            "",
            0,
            "",
        )
    ]
    detail = []
    if record.get("odometer") is not None:
        detail.append(t(language, "record_km_label", value=num(language, record["odometer"])))
    if record.get("cost") is not None:
        detail.append(t(language, "record_cost_label", value=num(language, record["cost"])))
    if detail:
        cards.append(("🛣️", detail[0], " · ".join(detail[1:]), "", 0, ""))
    if record.get("notes"):
        cards.append((
            "📝", t(language, "record_notes_label"), clamp_text(record["notes"], 220), "", 0, ""
        ))
    if reminder is None:
        cards.append(("🔕", t(language, "record_no_reminder_label"), "", "", 0, ""))
    else:
        if reminder.get("done_at"):
            status, badge, tone = t(language, "record_reminder_done"), "", 0
        elif reminder.get("failed_at"):
            status, badge, tone = t(language, "record_reminder_failed"), "", 0
        else:
            status = t(language, "record_reminder_pending")
            badge, tone = due_badge(language, reminder["due_on"], today, show_date=False)
        cards.append((
            "🔔",
            t(language, "record_reminder_label", date=date_text(language, reminder["due_on"])),
            status,
            badge,
            tone,
            "" if reminder.get("done_at") or reminder.get("failed_at") else f"rem:{record['id']}",
        ))
    return build_screen(
        language,
        caption=f"🧾 {record['label']} · {car['name']}",
        head=(clamp_text(record["label"], 34), car["name"]),
        cards=cards,
        grid=[(t(language, "delete_service"), f"delr:{record['id']}", TONE_DANGER, "🗑️")],
        actions=[(t(language, "back_to_history"), f"hist:{car['id']}:0", TONE_PRIMARY, "↩️")],
    )


def record_delete_confirm_view(language, record, car):
    return build_screen(
        language,
        caption=f"🗑️ {t(language, 'delete_service_title')} · {record['label']}",
        head=(t(language, "delete_service_title"), f"{record['label']} · {car['name']}"),
        cards=[("🗑️", record["label"], t(language, "delete_service_line"), "", 0, "")],
        actions=[
            (t(language, "confirm_delete"), f"delr_yes:{record['id']}", TONE_DANGER, "🗑️"),
            (t(language, "cancel"), f"rec:{record['id']}", 0, "↩️"),
        ],
    )


def car_delete_confirm_view(language, car):
    return build_screen(
        language,
        caption=f"🗑️ {t(language, 'delete_car_title')} · {car['name']}",
        head=(t(language, "delete_car_title"), car["name"]),
        cards=[("🗑️", car["name"], t(language, "delete_car_line"), "", 0, "")],
        actions=[
            (t(language, "confirm_delete"), f"delc_yes:{car['id']}", TONE_DANGER, "🗑️"),
            (t(language, "cancel"), f"car:{car['id']}", 0, "↩️"),
        ],
    )


# --------------------------------------------------------------------------- rich notices


def car_name_prompt(language, rename=False):
    if rename:
        title_key, lines_key = "prompt_rename_title", "prompt_rename_lines"
    else:
        title_key, lines_key = "prompt_car_title", "prompt_car_lines"
    return rich_notice(language, t(language, title_key), t(language, lines_key))


def service_name_prompt(language):
    return rich_notice(
        language, t(language, "prompt_service_name_title"), t(language, "prompt_service_name_lines")
    )


def date_prompt(language):
    return rich_notice(language, t(language, "prompt_date_title"), t(language, "prompt_date_lines"))


def months_prompt(language):
    return rich_notice(language, t(language, "prompt_months_title"), t(language, "prompt_months_lines"))


def field_prompt(language, field):
    title = t(language, f"prompt_{field}_title")
    lines = t(language, f"prompt_{field}_lines")
    return rich_notice(language, title, lines)


def help_message(language):
    lines = list(t(language, "help_lines")) + [t(language, "help_footer")]
    return rich_notice(
        language,
        t(language, "help_title"),
        lines,
        footer=t(language, "help_commands"),
        keyboard={"inline_keyboard": [[
            {"text": t(language, "home"), "callback_data": "home", "style": "primary"}
        ]]},
    )


def language_message(language):
    buttons = []
    for code, label in (("fa", "فارسی"), ("en", "English")):
        entry = {"text": ("✓ " if code == language else "") + label, "callback_data": f"lang:{code}"}
        if code == language:
            entry["style"] = "primary"
        buttons.append(entry)
    return rich_notice(
        language,
        "زبان / Language",
        ["زبان خود را انتخاب کنید · Choose your language"],
        keyboard={"inline_keyboard": [buttons]},
    )


def note_message(language, title, lines=(), footer=None, keyboard=None):
    """A standalone rich notice (validation errors, hints)."""
    return rich_notice(language, title, lines, footer, keyboard=keyboard)


def edit_prompt_note(chat_id, message_id, language, title, lines=()):
    """Replace a prompt / notification message (rich or text) with a short note."""
    rich, plain = _rich_from_parts(title, lines)
    params = {
        "chat_id": chat_id,
        "message_id": message_id,
        "rich_message": {"html": rich, "is_rtl": language == "fa"},
        "reply_markup": {"inline_keyboard": []},
    }
    fallback = {
        "method": "sendMessage",
        "params": {"chat_id": chat_id, "text": plain, "parse_mode": "HTML"},
        "fallback": None,
    }
    return {"method": "editMessageText", "params": params, "fallback": fallback}
