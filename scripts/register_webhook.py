"""Register the Telegram webhook without putting secrets in argv or shell history."""

import json
import re
from getpass import getpass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def main():
    url = input("Worker URL (https://…workers.dev): ").strip().rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment:
        raise SystemExit("Enter the HTTPS URL shown by the Worker deployment.")
    if parsed.path not in ("", "/telegram") or parsed.username or parsed.password:
        raise SystemExit("Enter the Worker base URL or its /telegram endpoint.")
    if not parsed.path:
        url += "/telegram"

    token = getpass("BotFather token: ").strip()
    secret = getpass("TELEGRAM_WEBHOOK_SECRET from the Worker setup: ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SystemExit("The BotFather token format is invalid.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", secret):
        raise SystemExit("Use 1–256 letters, digits, underscores, or hyphens for the webhook secret.")

    params = {
        "url": url,
        "secret_token": secret,
        "allowed_updates": ["message", "callback_query", "widget_query"],
        "max_connections": 1,
    }
    request = Request(
        f"https://api.telegram.org/bot{token}/setWebhook",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
    except HTTPError as error:
        raise SystemExit(f"Telegram rejected webhook registration (HTTP {error.code}).") from None
    except (URLError, OSError, ValueError):
        raise SystemExit("Could not reach the Telegram Bot API.") from None
    if not result.get("ok"):
        raise SystemExit("Telegram rejected webhook registration.")
    print("Webhook registered. Open the bot in Telegram and send /start.")


if __name__ == "__main__":
    main()
