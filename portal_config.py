from datetime import datetime, time as dt_time, timedelta

import pytz


# ==========================================
# ⚙️ CORE GOOGLE SHEETS & CACHE CONFIGURATION
# ==========================================
MASTER_SHEET_ID = "1faXF9pNeKu5PrP7d-cwcQrBUd965tGZF3rWtO9s5eLY"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

BAGHDAD_TZ_NAME = "Asia/Baghdad"
ROOM_LOCK_MINUTES = 20

# Cache durations (seconds)
TTL_MEETINGS_DATA = 3600
TTL_REGISTERED_EMAILS = 600
TTL_TODAYS_ATTENDEES = 60
TTL_SCHEDULE = 300
TTL_CRUCIBLE_CONFIG = 300
TTL_CRUCIBLE_BOOKINGS = 30

# Retry settings for Google Sheets API (429 / transient errors)
API_MAX_RETRIES = 3
API_BASE_DELAY_SEC = 2.0

# Sunday closed-meeting eligibility rules
SUNDAY_REQUIRED_WED_MEETINGS = 4
SUNDAY_ELIGIBILITY_LOOKBACK_DAYS = 90

# ==========================================
# 📊 WORKSHEET NAMES & SHIFT-SAFE COLUMN ALIASES
# ==========================================
REGISTRATION_TAB_NAME = "Registration"
ATTENDANCE_TAB_NAME = "Attendance"
REMOVAL_LOG_TAB_NAME = "Removal Log"
REMOVAL_LOG_HEADERS = ["Timestamp", "Email Address", "Source"]

SCHEDULE_TAB_NAME = "Schedule"
SCHEDULE_HEADERS = [
    "Date",
    "Hijri_Date",
    "Holiday_Note",
    "Session_Type",
    "Display_Title",
    "Reading_Details",
    "Duration",
    "Service_Quarter",
]

# Wednesday dedicated Schedule tab & legacy fallback tab
WEDNESDAY_SCHEDULE_TAB_NAME = "Schedule"
WEDNESDAY_LEGACY_MEETINGS_TAB_NAME = "Meetings"
WEDNESDAY_SCHEDULE_HEADERS = [
    "Date",
    "Hijri_Date",
    "Holiday_Note",
    "Session_Type",
    "Display_Title",
    "Reading_Details",
    "Duration",
    "Reading_Counter",
]

SCHEDULE_VIEW_TARGET_YEAR = 2027

CRUCIBLE_BOOKINGS_TAB_NAME = "Crucible_Bookings"
CRUCIBLE_BOOKINGS_HEADERS = [
    "Crucible_Date",
    "Timestamp",
    "Email",
    "Member_Name",
    "Role",
    "Priority",
    "Status",
    "Notes",
]

CRUCIBLE_CONFIG_TAB_NAME = "Crucible_Config"

COLUMN_ALIASES = {
    "email": ["Email Address", "Email", "البريد الإلكتروني", "الإيميل"],
    "absences": ["Absences", "الغيابات"],
    "timestamp": ["Timestamp", "طابع زمني", "التاريخ"],
    "meeting_link": ["Meeting Link", "Zoom Link", "رابط الاجتماع"],
    "parallel_link": ["Parallel Meeting Link", "Parallel Zoom Link", "رابط الاجتماع الموازي"],
}

LEGAL_ADULT_PLEDGE_RECORD = "أتعهد إني بالغ قانونيا حسب قوانين بلد الإقامة"

# ==========================================
# 🔥 CRUCIBLE DEFAULTS, ROLES & SESSION TYPES
# ==========================================
CRUCIBLE_DEFAULTS = {
    "MAX_SPEAKERS_TOTAL": 5,
    "MIN_EVALUATORS_1Y": 3,
    "MAX_SPEAKERS_6M": 2,
    "MAX_LISTENERS": 10,
    "ALLOW_FOLLOWUP_TRACK": True,
    "BOOKING_OPEN_DAYS_BEFORE": 30,
    "PARALLEL_ZOOM_ENABLED": True,
    "CRUCIBLE_START_TIME_UTC": "18:00",
    "CRUCIBLE_PART_MINUTES": 60,
    "MEET_TITLE_PREFIX": "لقاء الأحد",
    "OVERRIDE_FOR_DATE": "",
    "MEET_LINK_1_OVERRIDE": "",
    "MEET_LINK_2_OVERRIDE": "",
    "CRUCIBLE_GUIDE_URL": "",
}

CRUCIBLE_ROLE_LABELS = {
    "SPEAKER_1Y": "🎙️ متحدث ومُقيِّم (رصانة سنة كاملة+ وموجّه)",
    "SPEAKER_6M": "🎙️ متحدث (رصانة 6 أشهر+ وموجّه)",
    "LISTENER": "🎧 مستمع صامت (رصانة 3 أشهر+ وموجّه)",
    "FOLLOWUP": "🔁 متابعة الشهر السابق (أول 15 دقيقة — لمتحدثي الجلسة الماضية)",
}

CRUCIBLE_STATUS_LABELS = {
    "CONFIRMED": "✅ مؤكد",
    "WAITLIST": "⏳ قائمة الاحتياط",
    "CANCELLED": "❌ ملغى",
}

SUNDAY_SESSION_TYPES = [
    "STEP_1",
    "STEP_10",
    "LITERATURE",
    "CRUCIBLE",
    "BUSINESS",
    "GULF_DAY",
    "CANCELLED",
]

SUNDAY_SESSION_LABELS = {
    "STEP_1": "تطبيق الخطوة الأولى",
    "STEP_10": "تطبيق الخطوة العاشرة",
    "LITERATURE": "دراسة الأدبيات",
    "CRUCIBLE": "بوتقة التعافي",
    "BUSINESS": "اجتماع العمل",
    "GULF_DAY": "يوم الخليج",
    "CANCELLED": "اجتماع ملغى",
    "REGULAR": "اجتماع الأحد",
}

SUNDAY_DEFAULT_TITLES = {
    "STEP_1": "اجتماع تطبيق الخطوة الأولى",
    "STEP_10": "اجتماع تطبيق الخطوة العاشرة",
    "LITERATURE": "اجتماع دراسة الأدبيات",
    "CRUCIBLE": "اجتماع بوتقة التعافي",
    "BUSINESS": "اجتماع العمل",
    "GULF_DAY": "يوم الخليج",
    "CANCELLED": "اجتماع ملغى",
}

SUNDAY_DEFAULT_READINGS = {
    "STEP_1": "تُقرأ أسئلة جرد الشهوة الباطنة الـ 18 (تطبيق الخطوة الأولى)",
    "STEP_10": "تُقرأ الخطوة العاشرة كاملة من الكتاب الكبير مع مشاركة حيّة حول العيوب الأربعة",
    "LITERATURE": "قراءة متسلسلة من الكتاب المختار حالياً من قِبل المجموعة حتى إنهائه",
    "CRUCIBLE": "جلسة خاصة بالتسجيل المسبق عبر Google Meet (ساعتان) — مع إتاحة قاعة للاجتماع الموازي وإعفاء الغياب",
    "BUSINESS": "اجتماع العمل الربع سنوي لضمير المجموعة وتحديث الخدمة",
    "GULF_DAY": "اجتماع غير تقليدي للاحتفال بتأسيس زمالة الخليج والتحول من اجتماع إلى مجموعة",
    "CANCELLED": "الاجتماع ملغى لهذا الأسبوع مع إعفاء تام من الغياب",
}

# ==========================================
# 📖 WEDNESDAY SCHEDULE TYPES, DEFAULTS & CANONICAL READING CYCLES
# ==========================================
WEDNESDAY_TYPE_WORKSHOP = "ورشة الخطوات"
WEDNESDAY_TYPE_WHITE_BOOK = "قراءة من الكتاب الأبيض"
WEDNESDAY_TYPE_BIG_BOOK = "قراءة من الكتاب الكبير"
WEDNESDAY_TYPE_SPECIAL = "جلسة خاصة"
WEDNESDAY_TYPE_CANCELLED = "اجتماع ملغى"

WEDNESDAY_SESSION_TYPES = [
    WEDNESDAY_TYPE_WORKSHOP,
    WEDNESDAY_TYPE_WHITE_BOOK,
    WEDNESDAY_TYPE_BIG_BOOK,
    WEDNESDAY_TYPE_SPECIAL,
    WEDNESDAY_TYPE_CANCELLED,
]

WEDNESDAY_SESSION_LABELS = {
    WEDNESDAY_TYPE_WORKSHOP: "🛠️ ورشة الخطوات",
    WEDNESDAY_TYPE_WHITE_BOOK: "📘 قراءة من الكتاب الأبيض",
    WEDNESDAY_TYPE_BIG_BOOK: "📗 قراءة من الكتاب الكبير",
    WEDNESDAY_TYPE_SPECIAL: "✨ جلسة خاصة",
    WEDNESDAY_TYPE_CANCELLED: "🚫 اجتماع ملغى",
    "STEP_WORKSHOP": "🛠️ ورشة الخطوات",
    "WHITE_BOOK": "📘 قراءة من الكتاب الأبيض",
    "BIG_BOOK": "📗 قراءة من الكتاب الكبير",
    "SPECIAL": "✨ جلسة خاصة",
    "CANCELLED": "🚫 اجتماع ملغى",
    "REGULAR": "اجتماع الأربعاء",
}

WEDNESDAY_DEFAULT_TITLES = {
    WEDNESDAY_TYPE_WORKSHOP: "ورشة الخطوات",
    WEDNESDAY_TYPE_WHITE_BOOK: "قراءة من الكتاب الأبيض",
    WEDNESDAY_TYPE_BIG_BOOK: "قراءة من الكتاب الكبير",
    WEDNESDAY_TYPE_SPECIAL: "جلسة خاصة",
    WEDNESDAY_TYPE_CANCELLED: "اجتماع ملغى",
}

WEDNESDAY_WORKSHOP_DETAILS = "جلسة تطبيق الخطوات الـ 12"
WEDNESDAY_WORKSHOP_DURATION = "ساعتين إلى ثلاث ساعات"
WEDNESDAY_REGULAR_DURATION = "90 دقيقة"

WEDNESDAY_DEFAULT_READINGS = {
    WEDNESDAY_TYPE_WORKSHOP: WEDNESDAY_WORKSHOP_DETAILS,
    WEDNESDAY_TYPE_WHITE_BOOK: "قراءة متسلسلة من الكتاب الأبيض لزمالة مدمني الجنس المجهولين",
    WEDNESDAY_TYPE_BIG_BOOK: "قراءة متسلسلة من الكتاب الكبير",
    WEDNESDAY_TYPE_SPECIAL: "جلسة موضوعية خاصة يحددها ضمير المجموعة",
    WEDNESDAY_TYPE_CANCELLED: "الاجتماع ملغى لهذا الأسبوع مع إعفاء تام من الغياب",
}

WEDNESDAY_DEFAULT_DURATIONS = {
    WEDNESDAY_TYPE_WORKSHOP: WEDNESDAY_WORKSHOP_DURATION,
    WEDNESDAY_TYPE_WHITE_BOOK: WEDNESDAY_REGULAR_DURATION,
    WEDNESDAY_TYPE_BIG_BOOK: WEDNESDAY_REGULAR_DURATION,
    WEDNESDAY_TYPE_SPECIAL: WEDNESDAY_REGULAR_DURATION,
    WEDNESDAY_TYPE_CANCELLED: "0 دقيقة",
}

# Canonical 13-unit White Book reading loop (continuous across years)
WEDNESDAY_WHITE_BOOK_CYCLE = [
    "الاجتماعات – كيف تؤثر + تعريف الرصانة",
    "المقدمة - قصة شخصية",
    "المشكلة: السكر الجنسي + الشهوة القوة وراء الإدمان",
    'المشكلة: الأساس الروحي للإدمان + ملحوظة عن استخدام مصطلح "روحاني"',
    "الحل: البدء: خطوة صفر",
    "كيف تُؤثِّر - الواقع العملي + التسليم — الخطوات واحد واثنان وثلاثة",
    "تصويب الأضرار - الخطوات أربعة حتى عشرة",
    "الخطوة أربعة + الخطوة خمسة",
    "الخطوتان ستة وسبعة + الخطوتان ثمانية وتسعة",
    "الخطوة عشرة + الخطوة أحد عشر",
    "الخطوة اثنا عشر",
    "التغلب على الشهوة والإغراء",
    "الجزء الثالث رِفقة الرصانة: بدء مجموعة س.م جديدة",
]

# Canonical 14-unit Big Book reading loop (continuous across years)
WEDNESDAY_BIG_BOOK_CYCLE = [
    "تمهيد + المقدمات",
    "رأي الطبيب",
    "قصة بيل",
    "هناك حل",
    "المزيد عن إدمان الكحول",
    "نحن اللا أدريون",
    "كيف تُؤثِّر",
    "الانتقال إلى التطبيق",
    "العمل مع الآخرين",
    "إلى الزوجات",
    "الأسرة بعد ذلك",
    "لأصحاب الأعمال",
    "رؤية من أجلك",
    "كابوس الطبيب بوب",
]

# ==========================================
# ⏰ SINGLE SOURCE OF TRUTH: MEETING SCHEDULES (BAGHDAD TIME)
# ==========================================
# Python weekday(): Monday=0, Tuesday=1, Wednesday=2, ..., Sunday=6
MEETING_SCHEDULES = {
    "الأحد": {
        "key": "sunday",
        "weekday": 6,
        "title": "اجتماع الأحد (المغلق)",
        "day_name": "الأحد",
        "open": (20, 45),
        "start": (21, 0),
        "close": (21, 20),
        "end": (22, 30),
        "supports_crucible": True,
    },
    "الأربعاء": {
        "key": "wednesday",
        "weekday": 2,
        "title": "اجتماع الأربعاء (المفتوح)",
        "day_name": "الأربعاء",
        "open": (20, 15),
        "start": (20, 30),
        "close": (20, 50),
        "end": (22, 15),
        "supports_crucible": False,
    },
}

# Derived convenience constants (kept synced with MEETING_SCHEDULES)
SUN_OPEN_HOUR, SUN_OPEN_MIN = MEETING_SCHEDULES["الأحد"]["open"]
SUN_CLOSE_HOUR, SUN_CLOSE_MIN = MEETING_SCHEDULES["الأحد"]["close"]
SUN_END_HOUR, SUN_END_MIN = MEETING_SCHEDULES["الأحد"]["end"]

WED_OPEN_HOUR, WED_OPEN_MIN = MEETING_SCHEDULES["الأربعاء"]["open"]
WED_CLOSE_HOUR, WED_CLOSE_MIN = MEETING_SCHEDULES["الأربعاء"]["close"]
WED_END_HOUR, WED_END_MIN = MEETING_SCHEDULES["الأربعاء"]["end"]

# ==========================================
# 🌍 ARABIC CITIES DROPDOWN DICTIONARY
# ==========================================
ARABIC_CITY_NAMES = {
    "Asia/Baghdad": "بغداد (العراق)",
    "Asia/Riyadh": "الرياض (السعودية)",
    "Asia/Dubai": "دبي (الإمارات)",
    "Asia/Muscat": "مسقط (عُمان)",
    "Asia/Kuwait": "الكويت",
    "Asia/Qatar": "الدوحة (قطر)",
    "Asia/Bahrain": "المنامة (البحرين)",
    "Asia/Amman": "عمّان (الأردن)",
    "Asia/Beirut": "بيروت (لبنان)",
    "Asia/Damascus": "دمشق (سوريا)",
    "Asia/Gaza": "غزة (فلسطين)",
    "Asia/Hebron": "الخليل (فلسطين)",
    "Asia/Jerusalem": "القدس",
    "Asia/Aden": "عدن (اليمن)",
    "Africa/Cairo": "القاهرة (مصر)",
    "Africa/Khartoum": "الخرطوم (السودان)",
    "Africa/Tripoli": "طرابلس (ليبيا)",
    "Africa/Tunis": "تونس",
    "Africa/Algiers": "الجزائر",
    "Africa/Casablanca": "الدار البيضاء (المغرب)",
    "Europe/Istanbul": "إسطنبول (تركيا)",
    "Europe/London": "لندن (بريطانيا)",
    "Europe/Berlin": "برلين (ألمانيا)",
    "Europe/Paris": "باريس (فرنسا)",
    "Europe/Stockholm": "ستوكهولم (السويد)",
    "America/New_York": "نيويورك (الساحل الشرقي لأمريكا)",
    "America/Chicago": "شيكاغو (وسط أمريكا)",
    "America/Los_Angeles": "لوس أنجلوس (الساحل الغربي)",
    "America/Toronto": "تورونتو (كندا)",
    "Australia/Sydney": "سيدني (أستراليا)",
}


# ==========================================
# 🕒 SCHEDULE & DYNAMIC TIME FORMATTING HELPERS
# ==========================================
def get_baghdad_tz():
    """Return the Asia/Baghdad pytz timezone object."""
    return pytz.timezone(BAGHDAD_TZ_NAME)


def format_arabic_12h(hour, minute):
    """Format 24-hour (hour, minute) into Arabic 12-hour text, e.g. '8:15 مساءً'."""
    period = "مساءً" if hour >= 12 else "صباحاً"
    h12 = hour % 12
    if h12 == 0:
        h12 = 12
    return f"{h12}:{minute:02d} {period}"


def build_ref_time_text(meeting_day_name):
    """
    Dynamically generate the Baghdad/Riyadh schedule description for registration popups
    directly from MEETING_SCHEDULES so popup text never drifts from gate hours.
    """
    sched = MEETING_SCHEDULES[meeting_day_name]
    open_str = format_arabic_12h(*sched["open"])
    close_str = format_arabic_12h(*sched["close"])
    start_str = format_arabic_12h(*sched["start"])
    return f"تفتح البوابة من {open_str} حتى {close_str} (يبدأ الاجتماع الساعة {start_str})"


def get_next_meeting_window(now_baghdad, target_weekday, open_h, open_m, close_h, close_m, end_h, end_m):
    """Return (open_dt, close_dt, end_dt) in Baghdad time for the current or next occurrence."""
    baghdad_tz = get_baghdad_tz()
    days_ahead = (target_weekday - now_baghdad.weekday()) % 7
    candidate_date = now_baghdad.date() + timedelta(days=days_ahead)

    end_dt = baghdad_tz.localize(datetime.combine(candidate_date, dt_time(end_h, end_m)))
    if days_ahead == 0 and now_baghdad > end_dt:
        candidate_date += timedelta(days=7)
        end_dt = baghdad_tz.localize(datetime.combine(candidate_date, dt_time(end_h, end_m)))

    open_dt = baghdad_tz.localize(datetime.combine(candidate_date, dt_time(open_h, open_m)))
    close_dt = baghdad_tz.localize(datetime.combine(candidate_date, dt_time(close_h, close_m)))
    return open_dt, close_dt, end_dt


def get_meeting_window_by_day(now_baghdad, meeting_day_name):
    """Return (open_dt, close_dt, end_dt) for a configured meeting day name."""
    sched = MEETING_SCHEDULES[meeting_day_name]
    return get_next_meeting_window(
        now_baghdad,
        sched["weekday"],
        sched["open"][0],
        sched["open"][1],
        sched["close"][0],
        sched["close"][1],
        sched["end"][0],
        sched["end"][1],
    )


def get_portal_time_state(now_baghdad, is_testing=False):
    """
    Compute all meeting windows, next upcoming meeting, and live gate status
    ('CLOSED', 'OPEN_NEW', or 'REJOIN_ONLY') from MEETING_SCHEDULES.
    """
    sun_open_dt, sun_close_dt, sun_end_dt = get_meeting_window_by_day(now_baghdad, "الأحد")
    wed_open_dt, wed_close_dt, wed_end_dt = get_meeting_window_by_day(now_baghdad, "الأربعاء")

    if sun_open_dt <= wed_open_dt:
        next_meeting_day_name = "الأحد"
        next_meeting_open_dt = sun_open_dt
    else:
        next_meeting_day_name = "الأربعاء"
        next_meeting_open_dt = wed_open_dt

    weekday = now_baghdad.weekday()
    now_time = now_baghdad.time()

    gate_status = "CLOSED"
    active_meeting_day = "الأحد" if weekday == MEETING_SCHEDULES["الأحد"]["weekday"] else "الأربعاء"

    if is_testing:
        gate_status = "OPEN_NEW"
    else:
        for day_name, sched in MEETING_SCHEDULES.items():
            if weekday == sched["weekday"]:
                open_t = dt_time(*sched["open"])
                close_t = dt_time(*sched["close"])
                end_t = dt_time(*sched["end"])
                if open_t <= now_time <= close_t:
                    gate_status = "OPEN_NEW"
                    active_meeting_day = day_name
                elif close_t < now_time <= end_t:
                    gate_status = "REJOIN_ONLY"
                    active_meeting_day = day_name
                break

    return {
        "now": now_baghdad,
        "today_date_str": now_baghdad.strftime("%Y-%m-%d"),
        "weekday": weekday,
        "gate_status": gate_status,
        "active_meeting_day": active_meeting_day,
        "next_meeting_day_name": next_meeting_day_name,
        "next_meeting_open_dt": next_meeting_open_dt,
        "sun_open_dt": sun_open_dt,
        "sun_close_dt": sun_close_dt,
        "sun_end_dt": sun_end_dt,
        "wed_open_dt": wed_open_dt,
        "wed_close_dt": wed_close_dt,
        "wed_end_dt": wed_end_dt,
    }
