"""Date, calendar and reminder scheduling helpers.

All dates are stored as ISO Gregorian strings (YYYY-MM-DD). Persian users see
Jalali (Solar Hijri) dates in the interface and may type Jalali dates too.
Reminders fire at 09:00 Tehran time on the chosen day.
"""

from calendar import monthrange
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")
REMINDER_HOUR = 9
SNOOZE_DAYS = 7

JALALI_MONTHS = (
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
)
GREGORIAN_MONTHS_EN = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)


def reminder_date(serviced_on, months):
    """Add calendar months, clamping to the last day of a shorter month."""
    year, month = divmod(serviced_on.year * 12 + serviced_on.month - 1 + months, 12)
    month += 1
    return date(year, month, min(serviced_on.day, monthrange(year, month)[1]))


def reminder_timestamp(due_on):
    """Unix timestamp of 09:00 Tehran time on ``due_on``."""
    return int(datetime.combine(due_on, time(REMINDER_HOUR), TEHRAN).timestamp())


def tehran_now(now=None):
    """Current datetime in Tehran; ``now`` may be a Unix timestamp."""
    if now is None:
        return datetime.now(TEHRAN)
    return datetime.fromtimestamp(now, TEHRAN)


def date_of_timestamp(timestamp):
    return datetime.fromtimestamp(timestamp, TEHRAN).date()


def gregorian_to_jalali(gregorian):
    """Convert a Gregorian date to the Jalali (Solar Hijri) calendar."""
    gy, gm, gd = gregorian.year, gregorian.month, gregorian.day
    g_days_in_month = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    j_days_in_month = (31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29)
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + 365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + gd
        + sum(g_days_in_month[: gm - 1])
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def jalali_to_gregorian(jy, jm, jd):
    """Convert a Jalali (Solar Hijri) date to the Gregorian calendar."""
    if not (1 <= jm <= 12) or jd < 1:
        raise ValueError("invalid Jalali date")
    jy += 1595
    days = (
        -355668
        + 365 * jy
        + (jy // 33) * 8
        + ((jy % 33) + 3) // 4
        + jd
        + ((jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186)
    )
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    month_lengths = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    gm = 1
    for length in month_lengths:
        if gd <= length:
            break
        gd -= length
        gm += 1
    return date(gy, gm, gd)


def short_date(language, day):
    """Compact date: ``۹ دی`` in Persian, ``9 Jan`` in English."""
    if language == "fa":
        jy, jm, jd = gregorian_to_jalali(day)
        return f"{jd} {JALALI_MONTHS[jm - 1]}"
    return f"{day.day} {GREGORIAN_MONTHS_EN[day.month - 1]}"


def long_date(language, day):
    """Full date: ``۹ دی ۱۴۰۵`` in Persian, ``9 Jan 2026`` in English."""
    if language == "fa":
        jy, jm, jd = gregorian_to_jalali(day)
        return f"{jd} {JALALI_MONTHS[jm - 1]} {jy}"
    return f"{day.day} {GREGORIAN_MONTHS_EN[day.month - 1]} {day.year}"


def parse_date(text):
    """Parse a Gregorian or Jalali date typed by the user.

    Accepted separators are ``-``, ``/`` and ``.``. Years below 1700 are
    treated as Jalali. Returns ``None`` when the text is not a valid date.
    """
    parts = text.replace("/", "-").replace(".", "-").split("-")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    year, month, day = (int(part) for part in parts)
    try:
        if year < 1700:
            parsed = jalali_to_gregorian(year, month, day)
            if gregorian_to_jalali(parsed) != (year, month, day):
                return None
        else:
            parsed = date(year, month, day)
    except (ValueError, OverflowError):
        return None
    return parsed


def days_until(today, day):
    return (day - today).days
