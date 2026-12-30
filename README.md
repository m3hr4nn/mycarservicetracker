# My Car Service Tracker | دفترچهٔ سرویس خودرو

A Telegram bot for keeping a manual service history and setting reminders in Persian and English.

این ربات تلگرام برای ثبت دستی سوابق سرویس خودرو و تنظیم یادآوری به زبان فارسی و انگلیسی است.

## Using the bot

1. Open a private chat, type `/start`, and choose فارسی or English. Use `/language` to switch later.
2. Register each car by name. To log work, choose the car, service type and date. The odometer and notes are optional.
3. Choose a reminder interval in calendar months. An oil change suggests six months to check the oil and distance driven. A coolant / antifreeze change suggests twelve months. You can enter another interval for any service.
4. Review the date and press **Confirm reminder** to schedule it, or save the service without a reminder. Use **Service history** to see your entries, newest first.

## راهنمای استفاده

1. در گفت‌وگوی خصوصی با ربات، دستور `/start` را بفرستید و «فارسی» یا «English» را انتخاب کنید. برای تغییر زبان از `/language` استفاده کنید.
2. نام خودرو را ثبت کنید. برای ثبت سرویس، خودرو، نوع سرویس و تاریخ میلادی را وارد کنید. ورود عدد کیلومترشمار و یادداشت اختیاری است. می‌توانید از ارقام فارسی استفاده کنید.
3. برای تعویض روغن، یادآوری پیشنهادی شش ماه بعد است تا سطح روغن و مسافت طی‌شده را بررسی کنید. برای تعویض ضدیخ، فاصلهٔ پیشنهادی دوازده ماه است. می‌توانید فاصلهٔ دلخواه را به ماه وارد کنید.
4. تاریخ را بررسی کنید و «تأیید یادآوری» را بزنید یا سرویس را بدون یادآوری ذخیره کنید. برای دیدن سرویس‌های قبلی، «سوابق سرویس» را بزنید.

## Deploy to Cloudflare Workers Free

The Worker uses Telegram webhooks, Cloudflare D1 for records, and a Cron Trigger that checks for due reminders every five minutes. The included configuration binds the `mycarservicetracker` database in the owner's Cloudflare account. For another account, create a D1 database and put its name and ID in `wrangler.toml`.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js](https://nodejs.org/en/download). From the repository root, authorize Wrangler in your browser and run the D1 migration and initial deployment:

   ```bash
   uv run pywrangler login
   uv run pywrangler d1 migrations apply mycarservicetracker --remote
   uv run pywrangler deploy
   ```

2. In **Workers & Pages**, open **mycarservicetracker → Settings → Variables and Secrets**. Add the BotFather token as a **Secret** named `TELEGRAM_BOT_TOKEN`. Generate a separate value with `openssl rand -hex 32` and add that as a **Secret** named `TELEGRAM_WEBHOOK_SECRET`. Keep the two values private.
3. Register the webhook from your terminal. Enter the deployed `workers.dev` URL and the two values when prompted:

   ```bash
   python3 scripts/register_webhook.py
   ```

4. Open [@MyCarServiceTrackerBot](https://t.me/MyCarServiceTrackerBot) in Telegram and send `/start`. Register a car and record a service to verify that the bot replies and its history is available.

[Python Workers](https://developers.cloudflare.com/workers/languages/python/) · [D1 migrations](https://developers.cloudflare.com/d1/reference/migrations/) · [Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/)

## Run locally with polling

Requires Python 3.11 or later and system time-zone data for `Asia/Tehran`. Create a bot with [BotFather](https://t.me/BotFather), then run these commands from the repository root in Bash.

```bash
read -rsp 'Telegram bot token: ' TELEGRAM_BOT_TOKEN
export TELEGRAM_BOT_TOKEN
printf '\n'
python3 -m car_tracker
```

Run one polling instance using a separate test token if your live bot has an active webhook. Keep it running to deliver reminders on time. SQLite defaults to `data/tracker.sqlite3`. Set `CAR_TRACKER_DB` to use a different persistent path. Keep the token and database out of Git.

Dates use the Gregorian calendar. Reminders use 09:00 Tehran time and the date of the recorded service. When the target month is shorter, the last day of that month is used. If a confirmed reminder is already due or becomes due while the bot is offline, the bot attempts delivery when it next runs. Each reminder is sent once in normal operation. An interruption between Telegram accepting the message and SQLite recording the send can cause a repeat.

[Telegram Bot API](https://core.telegram.org/bots/api)
