from .bot import odometer_text, service_name
from .messages import display_number, tr

DUE_REMINDERS = """
SELECT r.service_id, c.chat_id, c.name AS car, u.language, s.kind, s.name,
       s.serviced_on, s.odometer
FROM reminders r
JOIN services s ON s.id = r.service_id
JOIN cars c ON c.id = s.car_id
JOIN drivers u ON u.chat_id = c.chat_id
WHERE r.sent_at IS NULL AND r.failed_at IS NULL AND r.retry_at <= ?
ORDER BY r.retry_at LIMIT 20
"""


def reminder_text(reminder):
    language = reminder["language"]
    text = tr(
        language, "reminder", car=reminder["car"], service=service_name(language, reminder),
        action=tr(language, f"reminder_{reminder['kind']}"),
        date=display_number(language, reminder["serviced_on"]),
    )
    if reminder["odometer"] is not None:
        reading = odometer_text(language, reminder["odometer"])
        text += "\n" + tr(language, "last_odometer", reading=reading)
    return text
