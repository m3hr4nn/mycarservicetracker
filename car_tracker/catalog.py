"""Service catalogue: kinds, icons, default reminder intervals and advice."""


class Kind:
    __slots__ = ("code", "icon", "fa", "en", "months", "action_fa", "action_en", "quick")

    def __init__(self, code, icon, fa, en, months, action_fa, action_en, quick=False):
        self.code = code
        self.icon = icon
        self.fa = fa
        self.en = en
        self.months = months
        self.action_fa = action_fa
        self.action_en = action_en
        self.quick = quick

    def label(self, language):
        return self.fa if language == "fa" else self.en

    def advice(self, language):
        return self.action_fa if language == "fa" else self.action_en


KINDS = (
    Kind(
        "oil", "🛢️", "روغن موتور", "Oil change", 6,
        "روغن موتور را تعویض کنید و کارکرد خودرو را بررسی کنید.",
        "Change the engine oil and check the odometer.",
        quick=True,
    ),
    Kind(
        "oil_filter", "🧪", "فیلتر روغن", "Oil filter", 6,
        "فیلتر روغن را تعویض کنید.",
        "Replace the oil filter.",
        quick=True,
    ),
    Kind(
        "air_filter", "🌬️", "فیلتر هوا", "Air filter", 12,
        "فیلتر هوای موتور را بررسی یا تعویض کنید.",
        "Check or replace the engine air filter.",
    ),
    Kind(
        "cabin_filter", "❄️", "فیلتر کابین", "Cabin filter", 12,
        "فیلتر کابین (تهویهٔ مطبوع) را تعویض کنید.",
        "Replace the cabin air filter.",
    ),
    Kind(
        "brake", "🛑", "سیستم ترمز", "Brakes", 12,
        "لنت و عملکرد سیستم ترمز را بررسی کنید.",
        "Check the brake pads and the braking system.",
        quick=True,
    ),
    Kind(
        "tire", "🛞", "لاستیک‌ها", "Tires", 24,
        "وضعیت و فشار باد لاستیک‌ها را بررسی کنید.",
        "Inspect the tires and check the pressure.",
        quick=True,
    ),
    Kind(
        "battery", "🔋", "باتری", "Battery", 24,
        "وضعیت باتری و جوش‌های آن را بررسی کنید.",
        "Check the battery and its terminals.",
        quick=True,
    ),
    Kind(
        "gearbox", "⚙️", "روغن گیربکس", "Gearbox oil", 24,
        "روغن گیربکس را بررسی یا تعویض کنید.",
        "Check or replace the gearbox oil.",
    ),
    Kind(
        "coolant", "💧", "ضدیخ", "Coolant", 12,
        "سطح و کیفیت ضدیخ (مایع خنک‌کننده) را بررسی کنید.",
        "Check the coolant level and condition.",
        quick=True,
    ),
    Kind(
        "inspection", "📋", "معاینهٔ فنی", "Inspection", 12,
        "زمان معاینهٔ فنی خودرو است.",
        "It's time for the vehicle's technical inspection.",
        quick=True,
    ),
    Kind(
        "insurance", "🛡️", "بیمه‌نامه", "Insurance", 12,
        "زمان تمدید بیمه‌نامهٔ خودرو است.",
        "It's time to renew the car insurance.",
        quick=True,
    ),
    Kind(
        "other", "🧰", "سرویس دیگر", "Other service", None,
        "زمان بررسی و انجام دوبارهٔ این سرویس است.",
        "It's time to check whether this service is due again.",
    ),
)

KIND_BY_CODE = {kind.code: kind for kind in KINDS}
QUICK_KINDS = tuple(kind for kind in KINDS if kind.quick)
COMMON_MONTHS = (3, 6, 12, 24)
# The original database constraint only allowed these three values in `kind`.
LEGACY_KINDS = ("oil", "coolant", "other")


def kind_lookup(code):
    return KIND_BY_CODE.get(code) or KIND_BY_CODE["other"]


def stored_kind_columns(code):
    """Map a catalogue code to the legacy ``kind`` column and the ``category``."""
    return (code if code in LEGACY_KINDS else "other", code)


def effective_kind(row):
    """Kind code of a service row, supporting rows created before categories."""
    try:
        category = row["category"]
    except (KeyError, IndexError):
        category = None
    code = category or row["kind"]
    return code if code in KIND_BY_CODE else "other"


def kind_icon(language, row):
    return kind_lookup(effective_kind(row)).icon


def service_label(language, row):
    """Human name of a service row: custom name when present, else kind label."""
    try:
        name = row["name"]
    except (KeyError, IndexError):
        name = None
    if name:
        return name
    return kind_lookup(effective_kind(row)).label(language)


def format_kind(language, row):
    """Short label: for "other" with a custom name, keep the custom name only."""
    return service_label(language, row)
