import os

# ==========================================
# ⚙️ CORE GOOGLE SHEETS & LINKS CONFIGURATION
# ==========================================
MASTER_SHEET_ID = "1faXF9pNeKu5PrP7d-cwcQrBUd965tGZF3rWtO9s5eLY"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

PORTAL_LINK = "https://sagulf-recovery-meeting-registration-and-check-in-2026.streamlit.app/"
CONTRIBUTION_LINK = (
    "https://sites.google.com/view/sexaholicsanonymousarabiangulf/"
    "%D8%A7%D9%84%D9%85%D8%B3%D8%A7%D9%87%D9%85%D8%A9-%D9%81%D9%8A-"
    "%D8%B2%D9%85%D8%A7%D9%84%D8%A9-%D8%A7%D9%84%D8%AE%D9%84%D9%8A%D8%AC"
)

# ==========================================
# 🔐 SECRETS & ADMIN CONTACTS
# ==========================================
GCP_SA = os.environ.get("GCP_SERVICE_ACCOUNT")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL")
APP_PASSWORD = os.environ.get("APP_PASSWORD")

ADMIN_EMAILS = "ameermam.sa@gmail.com, keepcomingback.29@gmail.com, sagulf.recovery@gmail.com"
STATIC_DRAFT_TO = "sagulf.recovery@gmail.com"

# ==========================================
# 🤖 EXECUTION MODE & RATE-LIMIT SETTINGS
# ==========================================
# Supported modes: "auto" (default daily full run), "daily", "special_dispatch", "maintenance"
ROBOT_MODE = os.environ.get("ROBOT_MODE", "auto").strip().lower() or "auto"

EMAIL_BATCH_SIZE = 45
EMAIL_BATCH_SLEEP_SEC = 3.0
ROW_DELETE_SLEEP_SEC = 1.5
API_MAX_RETRIES = 4
API_BASE_BACKOFF_SEC = 2.5

MAINTENANCE_ATTENDANCE_RETENTION_DAYS = 120
MAINTENANCE_INACTIVE_MEMBER_DAYS = 90

# ==========================================
# 🧾 AUTO-CREATED RUN LOG (IDEMPOTENCY & AUDIT)
# ==========================================
RUN_LOG_TAB_NAME = "Run Log"
RUN_LOG_HEADERS = [
    "Timestamp",
    "Run_Date",
    "Meeting_Day",
    "Meeting_Name",
    "Task_Type",
    "Session_Type",
    "Status",
    "Details",
]
RUN_LOG_RETENTION_DAYS = 180

# ==========================================
# 🌍 TIMEZONE & ARABIC CALENDAR SETTINGS
# ==========================================
BAGHDAD_TZ_NAME = "Asia/Baghdad"

DAYS_AR = {
    0: "الاثنين",
    1: "الثلاثاء",
    2: "الأربعاء",
    3: "الخميس",
    4: "الجمعة",
    5: "السبت",
    6: "الأحد",
}

DISPLAY_TIMEZONES = [
    ("Asia/Dubai", "الإمارات وعُمان (دبي/مسقط)"),
    ("Asia/Riyadh", "السعودية والكويت (مكة/الرياض)"),
    ("Asia/Baghdad", "العراق (بغداد)"),
    ("Asia/Amman", "الشام (عَمَّان/دمشق)"),
    ("Asia/Beirut", "لبنان (بيروت)"),
    ("Africa/Cairo", "مصر (القاهرة)"),
]

# ==========================================
# 📊 HEADER-BASED COLUMN ALIASES (SHIFT-SAFE)
# ==========================================
COLUMN_ALIASES = {
    "email": ["Email Address", "Email", "البريد الإلكتروني", "الإيميل"],
    "absences": ["Absences", "الغيابات"],
    "timestamp": ["Timestamp", "طابع زمني", "التاريخ"],
}

ATTENDANCE_TAB_CANDIDATES = ["Attendance", "Check-In Log"]
REGISTRATION_TAB_NAME = "Registration"

# ==========================================
# 📋 POLICY-DRIVEN MEETING REGISTRY
# ==========================================
# Adding a future meeting day or changing rules only requires updating this registry.
MEETING_POLICIES = {
    "الأحد": {
        "key": "sunday",
        "handler": "sunday",
        "topic_source": "cell",
        "topic_tab": "اجتماع اليوم",
        "topic_cell": "F9",
        "date_cell": "D9",
        "absence_policy": "suspend_then_90d_delete",
        "enable_90d_maintenance": True,
        "supports_special_sessions": True,
        "default_max_absences": 4,
        "default_utc_time": "17:30",
    },
    "الأربعاء": {
        "key": "wednesday",
        "handler": "wednesday",
        "topic_source": "table",
        "topic_tab": "Meetings",
        "absence_policy": "immediate_delete",
        "enable_90d_maintenance": False,
        "supports_special_sessions": False,
        "default_max_absences": 4,
        "default_utc_time": "17:30",
    },
}

# ==========================================
# 🏷️ SUNDAY SESSION CLASSIFICATION HOOKS (READY FOR PHASE 3)
# ==========================================
SUNDAY_SESSION_KEYWORDS = {
    "CRUCIBLE": ["بوتقة", "البوتقة", "بوتقة التعافي"],
    "BUSINESS": ["اجتماع العمل", "اجتماع عمل"],
    "GULF_DAY": ["يوم الخليج"],
    "CANCELLED": ["ملغي", "ملغى", "إلغاء الاجتماع"],
}


def get_meeting_policy(meeting_day_name):
    """Return the policy dictionary for a meeting day, with a safe generic fallback."""
    day_clean = str(meeting_day_name).strip()
    if day_clean in MEETING_POLICIES:
        return MEETING_POLICIES[day_clean]
    return {
        "key": "generic",
        "handler": "wednesday",
        "topic_source": "table",
        "topic_tab": "Meetings",
        "absence_policy": "suspend_then_90d_delete",
        "enable_90d_maintenance": True,
        "supports_special_sessions": False,
        "default_max_absences": 4,
        "default_utc_time": "17:30",
    }