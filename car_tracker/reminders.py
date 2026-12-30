"""Due reminder queries and notification builders (Worker cron + local polling)."""

from datetime import date

from . import views
from .catalog import effective_kind, kind_lookup
from .schedule import date_of_timestamp, tehran_now

DUE_REMINDERS = """
SELECT r.service_id, r.due_at, c.chat_id, c.name AS car_name, c.id AS car_id,
       u.language, s.kind, s.category, s.name, s.serviced_on, s.odometer
FROM reminders r
JOIN services s ON s.id = r.service_id
JOIN cars c ON c.id = s.car_id
JOIN drivers u ON u.chat_id = c.chat_id
WHERE r.sent_at IS NULL AND r.failed_at IS NULL AND r.done_at IS NULL AND r.retry_at <= ?
ORDER BY r.retry_at LIMIT 20
"""

CLAIM_REMINDER = """
UPDATE reminders SET retry_at = ?
WHERE service_id = ? AND retry_at <= ? AND sent_at IS NULL
  AND failed_at IS NULL AND done_at IS NULL
RETURNING service_id
"""


def reminder_info(row, language):
    code = effective_kind(row)
    kind = kind_lookup(code)
    return {
        "service_id": row["service_id"],
        "car_id": row["car_id"],
        "car_name": row["car_name"],
        "chat_id": row["chat_id"],
        "language": language,
        "kind": code,
        "label": row["name"] or kind.label(language),
        "icon": kind.icon,
        "serviced_on": date.fromisoformat(row["serviced_on"]),
        "odometer": row["odometer"],
        "due_on": date_of_timestamp(row["due_at"]),
    }


def reminder_entries(row, today=None):
    """Outbox entry for a due reminder, with rich/plain fallbacks inside."""
    language = row["language"]
    info = reminder_info(row, language)
    if today is None:
        today = tehran_now().date()
    return views.reminder_notification_entries(
        row["chat_id"], info, today
    )
