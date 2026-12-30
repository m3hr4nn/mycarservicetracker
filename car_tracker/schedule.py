from calendar import monthrange
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")
DEFAULT_MONTHS = {"oil": 6, "coolant": 12}


def reminder_date(serviced_on, months):
    year, month = divmod(serviced_on.year * 12 + serviced_on.month - 1 + months, 12)
    month += 1
    return date(year, month, min(serviced_on.day, monthrange(year, month)[1]))


def reminder_timestamp(due_on):
    return int(datetime.combine(due_on, time(9), TEHRAN).timestamp())
