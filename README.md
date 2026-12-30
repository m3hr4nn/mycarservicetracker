# My Car Service Tracker | دفترچهٔ سرویس خودرو

**Version 1.0.1** · A bilingual Persian/English Telegram bot for tracking car services and reminders, running on Cloudflare Workers (Python) with D1.

یک ربات تلگرام دوزبانه (فارسی/انگلیسی) برای ثبت سرویس‌های خودرو و یادآوری آن‌ها؛ روی Cloudflare Workers با Python و پایگاه‌دادهٔ D1.

The bot's dashboard is a **glassmorphism widget** drawn inside the Telegram message: a frosted glass sheet over a gradient backdrop with soft light blobs, translucent glass cards and buttons that morph in place when tapped. Every widget message also ships with a rich-message and a plain-text fallback, so the bot keeps working on any client.

داشبورد ربات یک **ویجت شیشه‌ای (Glassmorphism)** است که داخل حباب پیام تلگرام رسم می‌شود: یک لایهٔ مات شیشه‌ای روی پس‌زمینهٔ گرادیانی با لکه‌های نور نرم، کارت‌ها و دکمه‌های نیمه‌شفاف که با هر لمس، همان‌جا تغییر می‌کنند. هر پیام ویجت نسخهٔ جایگزین (پیام غنی و متن ساده) هم دارد تا ربات روی همهٔ کلاینت‌ها کار کند.

## Features

- **Glass dashboard**: one message per chat, updated in place through `editMessageWidgetData` — fast, smooth, and no chat spam. Supports Telegram's light and dark chat themes automatically.
- **Garage**: several cars per chat, each showing the latest odometer, last service and next reminder with a colour-coded status pill (soon / today / overdue).
- **Service log wizard**: 12 service types — engine oil, oil filter, air filter, cabin filter, brakes, tires, battery, gearbox oil, coolant, technical inspection, insurance and other — each with a suggested reminder interval. The flow is three steps: *service type → date → reminder*, followed by a confirmation card.
- **Quick log**: save a common service for today in two taps with its default reminder (great for "did an oil change today").
- **Optional details**: odometer, cost and notes can be added to any service without leaving the wizard.
- **Reminders**: sent at 09:00 Tehran time. Each due reminder is itself a glass card with **Done** and **In 1 week** buttons. The Reminders screen lists active reminders, opens a detail card, and supports snooze, done and delete.
- **History**: paginated service history per car, record details (date, odometer, cost, notes, reminder status) and safe deletion with confirmation.
- **Car management**: rename and delete cars (with confirmation; services and reminders are removed together).
- **Persian and English done properly**: natural copy in both languages; Persian uses Jalali (Solar Hijri) dates, Persian digits, RTL layout, proper نیم‌فاصله and typography. Dates can be typed in either calendar (`۱۴۰۵/۱۰/۰۹` or `2026-12-30`), as can «امروز» / «دیروز» / today / yesterday. English uses Gregorian dates (`30 Dec 2026`).
- **Commands**: `/start`, `/menu`, `/quick`, `/add`, `/cars`, `/reminders`, `/language`, `/help`, `/cancel`.
- **Safety**: every query is scoped to the driver's chat; prompt buttons are protected by a nonce; button payloads are stateless; updates are processed once (receipt table); the webhook is verified with a secret token.

## End-user flow

1. Send `/start`. You land on the glass dashboard (or a 3-step welcome card if you have no cars yet). The bot picks your language from Telegram and you can flip فارسی/English with the 🌐 button at any time.
2. Tap **افزودن خودرو / Add a car** and type the car name.
3. Tap **ثبت سرویس جدید / Log a service** (or **سریع / Quick**):
   - **Log a service**: type → date (Today / Yesterday / Another date…) → reminder (suggested interval or any value 1–120 months, or none) → confirm. Optional odometer, cost and notes are one tap away on the confirmation card.
   - **Quick**: choose a common service and it is saved for today with the suggested reminder.
4. Tap a car card for its page: reminders, quick actions, history, rename, delete.
5. When a reminder is due, the bot sends a glass reminder card with **انجام شد / Done** and **۱ هفته بعد / In 1 week**. You can also manage reminders from **یادآوری‌ها / Reminders** on the dashboard.
6. Any prompt that needs typing (car name, service name, date, months, odometer, cost, notes) arrives as a rich message with **Cancel** (and **Skip** where relevant) buttons; `Cancel` discards the flow, `Skip` leaves the field empty.

### راهنمای سریع فارسی

1. دستور `/start` را بفرستید تا داشبورد شیشه‌ای باز شود. زبان از تلگرام شما تشخیص داده می‌شود و با دکمهٔ 🌐 هر لحظه می‌توانید بین فارسی و English جابه‌جا شوید.
2. «افزودن خودرو» را بزنید و نام خودرو را بنویسید.
3. «ثبت سرویس جدید» را بزنید و سه مرحله را جلو بروید: نوع سرویس ← تاریخ (امروز، دیروز یا تاریخ دلخواه) ← یادآوری (فاصلهٔ پیشنهادی یا ۱ تا ۱۲۰ ماه یا بدون یادآوری). سپس کارت تأیید را ببینید و ثبت کنید. کیلومترشمار، هزینه و یادداشت اختیاری‌اند و از همان کارت قابل افزودن هستند.
4. برای ثبت فوری، «سریع» را بزنید؛ سرویس رایج با تاریخ امروز و یادآوری پیش‌فرض در یک لمس ثبت می‌شود.
5. کارت هر خودرو را بزنید تا صفحهٔ آن باز شود: یادآوری‌ها، تاریخچه، تغییر نام و حذف خودرو.
6. یادآوری‌ها ساعت ۹ صبح به وقت تهران می‌رسند و دکمه‌های «انجام شد» و «۱ هفته بعد» دارند. در بخش «یادآوری‌ها» می‌توانید همهٔ یادآوری‌های فعال را ببینید، به تعویق بیندازید یا حذف کنید.
7. تاریخ را می‌توانید شمسی (`۱۴۰۵/۱۰/۰۹`) یا میلادی (`2026-12-30`) بنویسید؛ «امروز» و «دیروز» هم پذیرفته می‌شوند.

## Glass UI inside Telegram

Telegram bots cannot run web pages inside a chat bubble, but the Bot API has **HTML widgets** (`sendWidget`) that are rendered natively inside the message by every Telegram app, with theme variables, `backdrop-filter`, gradients and a JavaScript sandbox driven by bot-owned state.

- `car_tracker/widget.py` holds the entire fixed widget: the glass CSS and a small renderer that redraws from `TelegramWidget.chatData`.
- Each screen (`car_tracker/views.py`) is a compact JSON state — header, cards, button grid, actions and an optional footnote — capped at 1024 bytes. `_fit_state` shortens long text so the cap is never exceeded.
- Buttons in the widget call `TelegramWidget.request(action)`; the Worker receives a `widget_query` update, answers it, runs the action and pushes the next state with `editMessageWidgetData`, so one message morphs between screens.
- The widget uses one `backdrop-filter` sheet and two blurred colour blobs (well inside Telegram's limit of 16 heavy elements and 2 `backdrop-filter` elements), and only profile-safe CSS.
- The HTML is self-contained, offline, and stays well under the 4096-byte compressed limit (currently ~2.9 KB).
- **Fallbacks**: `sendWidget → sendRichMessage → sendMessage`, and a failed widget edit falls back to sending a fresh widget. Inline buttons in fallbacks use Telegram's native button styles (`primary`, `success`, `danger`). Any callback from a fallback message routes through the same action handler.
- **Self-healing bot setup**: once per release the Worker calls `setWebhook` (adding `widget_query` to `allowed_updates`) and publishes the command list in English and Persian through `setMyCommands`; the revision is stored in the `meta` table.

## Data model (Cloudflare D1)

| Table | Purpose |
| --- | --- |
| `drivers` | `chat_id`, `language` (`en`/`fa`) and the current JSON `draft` (wizard state for pending input). |
| `cars` | `id`, `chat_id`, `name`. |
| `services` | `id`, `car_id`, legacy `kind` (`oil`/`coolant`/`other`), `category` (full service code, added in 0002), `name` (custom name for "other"), `serviced_on`, `odometer`, `notes`, `cost`. |
| `reminders` | One row per service: `due_at`, `retry_at`, `sent_at`, `failed_at`, `done_at`. |
| `telegram_updates` | Processed update ids for idempotent webhook delivery. |
| `meta` | Key/value settings, e.g. the bot-sync revision. |

Migration `migrations/0002_glass_tracker.sql` adds `services.category`, `services.cost`, `reminders.done_at` and the `meta` table. It is additive and keeps existing rows working.

## Deploy to Cloudflare Workers

The Worker uses Telegram webhooks, D1 for storage and a Cron Trigger that checks for due reminders every five minutes. `wrangler.toml` binds the `mycarservicetracker` database; for another account, create a D1 database and put its name and ID there.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js](https://nodejs.org/en/download). From the repository root, authorize Wrangler, apply migrations (including `0002_glass_tracker.sql`), and deploy:

   ```bash
   uv run pywrangler login
   uv run pywrangler d1 migrations apply mycarservicetracker --remote
   uv run pywrangler deploy
   ```

2. In **Workers & Pages → mycarservicetracker → Settings → Variables and Secrets**, add the BotFather token as a **Secret** named `TELEGRAM_BOT_TOKEN`. Generate a separate value with `openssl rand -hex 32` and add it as **Secret** `TELEGRAM_WEBHOOK_SECRET`.
3. Register the webhook from your terminal (enter the deployed `workers.dev` URL and the two values):

   ```bash
   python3 scripts/register_webhook.py
   ```

4. Open [@MyCarServiceTrackerBot](https://t.me/MyCarServiceTrackerBot) and send `/start`. On the first update after a deployment the Worker also refreshes the webhook's `allowed_updates` to include `widget_query` and publishes the bot commands, so widgets start working immediately.

If the repository is connected to **Workers Builds** (the Cloudflare GitHub integration), set the deploy command to `uv run pywrangler deploy` — the default `npx wrangler deploy` does not run `pywrangler sync` for Python Workers. `pyproject.toml` declares an explicit setuptools package list so Workers Builds' automatic `pip install .` dependency step succeeds.

[Python Workers](https://developers.cloudflare.com/workers/languages/python/) · [D1 migrations](https://developers.cloudflare.com/d1/reference/migrations/) · [Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/) · [Telegram widgets](https://core.telegram.org/bots/widgets) · [Bot API](https://core.telegram.org/bots/api)

## Run locally with polling

Requires Python 3.11+ and system time-zone data for `Asia/Tehran`. Create a bot with [BotFather](https://t.me/BotFather), then run:

```bash
read -rsp 'Telegram bot token: ' TELEGRAM_BOT_TOKEN
export TELEGRAM_BOT_TOKEN
printf '\n'
python3 -m car_tracker
```

Use a separate test token if your live bot has an active webhook. SQLite defaults to `data/tracker.sqlite3`; set `CAR_TRACKER_DB` to change it. Existing local databases are upgraded automatically with the new columns. Keep the token and database out of Git.

## Tests

The suite uses only the standard library and simulates Telegram (including widget state, taps, prompts and callbacks):

```bash
python3 -m unittest discover -s tests -t .
```

It covers the widget profile/size limits, both languages, the full service wizard with all optional fields, quick log, reminders lifecycle and cron delivery, fallback chains, migrations, legacy data, security scoping and the `/telegram` endpoint.

## Notes

- Dates are stored in Gregorian ISO format. Persian displays Jalali dates and accepts both calendars as input.
- Reminders fire at 09:00 Tehran time on the chosen day; when the target month is shorter, the last day of that month is used. If a reminder is due while the bot is offline, it is delivered on the next run. Each reminder is sent once unless snoozed.
- Widgets are sent only to private chats, as required by Telegram's production environment.
