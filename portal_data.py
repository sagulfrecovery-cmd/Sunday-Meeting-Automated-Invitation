from datetime import date, datetime, time as dt_time, timedelta
import math
import re
import threading
import time

import gspread
import pandas as pd
import streamlit as st
from google.oauth2.service_account import Credentials

import portal_config


# ==========================================
# 🔒 IN-PROCESS MUTEX & CHECK-IN DEDUPE CACHE
# ==========================================
# Serializes concurrent double-clicks / multi-tab writes within the Streamlit server process
# and avoids clearing global Sheets read caches on every single check-in during rush hour.
_WRITE_LOCK = threading.Lock()
_RECORDED_CHECKINS = {}  # {(target_sheet_id, date_str): set(canonical_emails)}


# ==========================================
# 🛡️ RETRY, EMAIL, DATE & HEADER HELPERS
# ==========================================
def _is_retryable_error(exc):
    """Return True only for transient rate-limit or network errors."""
    if isinstance(exc, (gspread.exceptions.WorksheetNotFound, gspread.exceptions.SpreadsheetNotFound)):
        return False
    msg = str(exc).lower()
    retry_signals = [
        "429",
        "500",
        "502",
        "503",
        "504",
        "resource_exhausted",
        "quota",
        "rate limit",
        "timed out",
        "timeout",
        "connection reset",
        "temporarily unavailable",
    ]
    return any(sig in msg for sig in retry_signals)


def safe_execute(action_fn, max_retries=None, delay=None):
    """Execute a Google Sheets API call with exponential backoff on transient failures."""
    retries = max_retries if max_retries is not None else portal_config.API_MAX_RETRIES
    base_delay = delay if delay is not None else portal_config.API_BASE_DELAY_SEC

    for attempt in range(retries):
        try:
            return action_fn()
        except Exception as exc:
            if attempt < retries - 1 and _is_retryable_error(exc):
                time.sleep(base_delay * (attempt + 1))
                continue
            raise


def _update_range_compat(ws, range_a1, values_2d, value_input_option="RAW"):
    """
    Version-safe worksheet range update compatible with BOTH gspread 5.x and gspread 6.x
    (gspread 6.0 swapped positional argument order for Worksheet.update).
    """
    return safe_execute(
        lambda: ws.update(
            range_name=range_a1,
            values=values_2d,
            value_input_option=value_input_option,
        )
    )


def _is_valid_http_url(url):
    low = str(url or "").strip().lower()
    return low.startswith("https://") or low.startswith("http://")


def is_valid_email_format(email_str):
    """Lightweight client-side email syntax validation to block junk before any Sheets API call."""
    em = str(email_str or "").strip()
    if not em or " " in em or em.count("@") != 1:
        return False
    local, domain = em.split("@", 1)
    return bool(local) and "." in domain and not domain.startswith(".") and not domain.endswith(".")


def canonicalize_email(email_str):
    """
    Normalize an email for duplicate detection:
      - Lowercase and strip whitespace.
      - For gmail.com / googlemail.com, strip dots and '+alias' in the local part
        so 'a.b+1@gmail.com' and 'ab@gmail.com' resolve to the same canonical identity.
    """
    em = str(email_str or "").strip().lower()
    if not em or "@" not in em:
        return em
    local, domain = em.split("@", 1)
    if domain in ("gmail.com", "googlemail.com"):
        local = local.split("+", 1)[0].replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def is_email_in_list(email_str, email_list):
    """Return True if email_str matches any entry in email_list (case- & Gmail-alias-aware)."""
    target_canon = canonicalize_email(email_str)
    if not target_canon:
        return False
    return any(canonicalize_email(e) == target_canon for e in (email_list or []))


def _prune_old_checkin_cache(keep_date_str):
    """Prevent unbounded memory growth by keeping only today's check-in buckets."""
    stale_keys = [k for k in list(_RECORDED_CHECKINS.keys()) if k[1] != keep_date_str]
    for k in stale_keys:
        _RECORDED_CHECKINS.pop(k, None)


def normalize_iso_date(value):
    """Normalize a cell date value into 'YYYY-MM-DD' string (or '' if invalid)."""
    if value is None:
        return ""
    raw = str(value).strip()
    if not raw:
        return ""
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        candidate = raw[:10]
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            return candidate
        except ValueError:
            pass
    ts = pd.to_datetime(raw, errors="coerce")
    if pd.isna(ts):
        return ""
    return ts.strftime("%Y-%m-%d")


def _parse_bool(value, default=False):
    if isinstance(value, bool):
        return value
    raw = str(value or "").strip().upper()
    if raw in ("TRUE", "1", "YES", "Y", "نعم"):
        return True
    if raw in ("FALSE", "0", "NO", "N", "لا"):
        return False
    return default


def _parse_int(value, default=0):
    try:
        if value is None or str(value).strip() == "":
            return default
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return default


def resolve_column_name(columns, alias_key):
    """Find a DataFrame column name using portal_config.COLUMN_ALIASES."""
    candidates = portal_config.COLUMN_ALIASES.get(alias_key, [])
    normalized_map = {str(col).strip().lower(): col for col in columns}
    for cand in candidates:
        cand_norm = cand.strip().lower()
        if cand_norm in normalized_map:
            return normalized_map[cand_norm]
    return None


def resolve_column_index_0based(header_row, alias_key, fallback_idx=None):
    """Find a 0-based column index from a raw header row list, with optional fallback."""
    candidates = [c.strip().lower() for c in portal_config.COLUMN_ALIASES.get(alias_key, [])]
    for idx, header_val in enumerate(header_row):
        if str(header_val).strip().lower() in candidates:
            return idx
    return fallback_idx


def resolve_meeting_links(meeting_info):
    """
    Extract platform-agnostic main and parallel meeting URLs from a Master Sheet row
    using header aliases (works with both 'Zoom Link' and 'Meeting Link').
    """
    if meeting_info is None:
        return {"main_link": "", "parallel_link": ""}

    def _get_by_alias(alias_key):
        candidates = [c.strip().lower() for c in portal_config.COLUMN_ALIASES.get(alias_key, [])]
        for col in meeting_info.index:
            if str(col).strip().lower() in candidates:
                val = str(meeting_info.get(col, "")).strip()
                return "" if val.lower() == "nan" else val
        return ""

    return {
        "main_link": _get_by_alias("meeting_link"),
        "parallel_link": _get_by_alias("parallel_link"),
    }


def _extract_registered_emails_from_tab(reg_tab):
    """Extract normalized lowercase emails from Registration using raw values (immune to blank/duplicate extra headers)."""
    values = safe_execute(lambda: reg_tab.get_all_values())
    if not values or len(values) < 2:
        return []

    header_row = values[0]
    email_idx = resolve_column_index_0based(header_row, "email", fallback_idx=1)
    if email_idx is None:
        return []

    emails = []
    for row in values[1:]:
        if len(row) > email_idx:
            val = str(row[email_idx]).strip().lower()
            if val and val != "nan":
                emails.append(val)
    return emails


def _get_attendance_tab(target_db):
    """Return the Attendance worksheet, falling back to sheet1 to match live behavior."""
    try:
        return safe_execute(lambda: target_db.worksheet(portal_config.ATTENDANCE_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        return safe_execute(lambda: target_db.sheet1)


# ==========================================
# 🌙 PURE-PYTHON HIJRI CONVERTER (UMM AL-QURA)
# ==========================================
_HIJRI_MONTHS_AR = [
    "محرم", "صفر", "ربيع الأول", "ربيع الثاني",
    "جمادى الأولى", "جمادى الآخرة", "رجب", "شعبان",
    "رمضان", "شوال", "ذو القعدة", "ذو الحجة",
]
_MAKKAH_LAT = math.radians(21.4225)
_MAKKAH_LON = 39.8262


def _new_moon_jde(k):
    t = k / 1236.85
    t2, t3, t4 = t * t, t * t * t, t ** 4
    jde = (
        2451550.09766
        + 29.530588861 * k
        + 0.00015437 * t2
        - 0.000000150 * t3
        + 0.00000000073 * t4
    )
    e = 1 - 0.002516 * t - 0.0000074 * t2
    m = math.radians((2.5534 + 29.10535670 * k - 0.0000014 * t2 - 0.00000011 * t3) % 360)
    mp = math.radians((201.5643 + 385.81693528 * k + 0.0107582 * t2 + 0.00001238 * t3 - 0.000000058 * t4) % 360)
    f = math.radians((160.7108 + 390.67050284 * k - 0.0016118 * t2 - 0.00000227 * t3 + 0.000000011 * t4) % 360)
    om = math.radians((124.7746 - 1.56375588 * k + 0.0020672 * t2 + 0.00000215 * t3) % 360)
    corr = (
        -0.40720 * math.sin(mp)
        + 0.17241 * e * math.sin(m)
        + 0.01608 * math.sin(2 * mp)
        + 0.01039 * math.sin(2 * f)
        + 0.00739 * e * math.sin(mp - m)
        - 0.00514 * e * math.sin(mp + m)
        + 0.00208 * e * e * math.sin(2 * m)
        - 0.00111 * math.sin(mp - 2 * f)
        - 0.00057 * math.sin(mp + 2 * f)
        + 0.00056 * e * math.sin(2 * mp + m)
        - 0.00042 * math.sin(3 * mp)
        + 0.00042 * e * math.sin(m + 2 * f)
        + 0.00038 * e * math.sin(m - 2 * f)
        - 0.00024 * e * math.sin(2 * mp - m)
        - 0.00017 * math.sin(om)
        - 0.00007 * math.sin(mp + 2 * m)
        + 0.00004 * math.sin(2 * mp - 2 * f)
        + 0.00004 * math.sin(3 * m)
        + 0.00003 * math.sin(mp + m - 2 * f)
        + 0.00003 * math.sin(2 * mp + 2 * f)
        - 0.00003 * math.sin(mp + m + 2 * f)
        + 0.00003 * math.sin(mp - m + 2 * f)
        - 0.00002 * math.sin(mp - m - 2 * f)
        - 0.00002 * math.sin(3 * mp + m)
        + 0.00002 * math.sin(4 * mp)
    )
    return jde + corr


def _jd_from_utc(dt_obj):
    y, m, d = dt_obj.year, dt_obj.month, dt_obj.day
    day_frac = (dt_obj.hour + dt_obj.minute / 60.0 + dt_obj.second / 3600.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + day_frac + b - 1524.5


def _alt_at_utc(dt_utc, is_moon=False):
    jd = _jd_from_utc(dt_utc)
    t = (jd - 2451545.0) / 36525.0
    eps = math.radians(23.439291 - 0.0130042 * t)
    if not is_moon:
        l0 = (280.46646 + 36000.76983 * t) % 360
        m = math.radians((357.52911 + 35999.05029 * t) % 360)
        c = (1.914602 - 0.004817 * t) * math.sin(m) + 0.019993 * math.sin(2 * m) + 0.000289 * math.sin(3 * m)
        lam = math.radians((l0 + c) % 360)
        ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360
        dec = math.asin(math.sin(eps) * math.sin(lam))
    else:
        lp = (218.3164477 + 481267.88123421 * t) % 360
        d_ang = math.radians((297.8501921 + 445267.1114034 * t) % 360)
        m = math.radians((357.5291092 + 35999.0502909 * t) % 360)
        mp = math.radians((134.9633964 + 477198.8675055 * t) % 360)
        f = math.radians((93.2720950 + 483202.0175233 * t) % 360)
        lon = lp + (
            6.289 * math.sin(mp)
            + 1.274 * math.sin(2 * d_ang - mp)
            + 0.658 * math.sin(2 * d_ang)
            + 0.214 * math.sin(2 * mp)
            - 0.186 * math.sin(m)
            - 0.114 * math.sin(2 * f)
            + 0.059 * math.sin(2 * d_ang - 2 * mp)
            + 0.057 * math.sin(2 * d_ang - m - mp)
            + 0.053 * math.sin(2 * d_ang + mp)
            + 0.046 * math.sin(2 * d_ang - m)
            + 0.041 * math.sin(mp - m)
            - 0.035 * math.sin(d_ang)
            - 0.031 * math.sin(mp + m)
        )
        lat = (
            5.128 * math.sin(f)
            + 0.281 * math.sin(mp + f)
            + 0.278 * math.sin(mp - f)
            + 0.173 * math.sin(2 * d_ang - f)
            + 0.055 * math.sin(2 * d_ang + f - mp)
            + 0.046 * math.sin(2 * d_ang - f - mp)
            + 0.033 * math.sin(2 * d_ang + f)
        )
        lam, beta = math.radians(lon % 360), math.radians(lat)
        ra = math.degrees(
            math.atan2(math.sin(lam) * math.cos(eps) - math.tan(beta) * math.sin(eps), math.cos(lam))
        ) % 360
        dec = math.asin(math.sin(beta) * math.cos(eps) + math.cos(beta) * math.sin(eps) * math.sin(lam))
    gmst = (280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * t * t) % 360
    hour_angle = math.radians(((gmst + _MAKKAH_LON) % 360 - ra + 180) % 360 - 180)
    return math.degrees(
        math.asin(
            math.sin(_MAKKAH_LAT) * math.sin(dec)
            + math.cos(_MAKKAH_LAT) * math.cos(dec) * math.cos(hour_angle)
        )
    )


def _makkah_sunset_utc(d_obj):
    t0 = datetime(d_obj.year, d_obj.month, d_obj.day, 14, 0, 0)
    t1 = datetime(d_obj.year, d_obj.month, d_obj.day, 17, 0, 0)
    for _ in range(22):
        tm = t0 + (t1 - t0) / 2
        if _alt_at_utc(tm, is_moon=False) > -0.833:
            t0 = tm
        else:
            t1 = tm
    return t0


def greg_to_hijri_makkah(d_obj):
    """
    Pure-Python astronomical Umm al-Qura Hijri date converter (zero external API/packages).
    Returns (hijri_year, hijri_month, hijri_day, hijri_month_name_ar).
    """
    est_k = int((d_obj.year + (d_obj.month - 0.5) / 12.0 - 2000.0) * 12.3685)
    starts = []
    for k in range(est_k - 2, est_k + 2):
        idx = k - 327
        hy = 1448 + idx // 12
        hm = idx % 12 + 1
        nm_utc = datetime(2000, 1, 1, 12, 0, 0) + timedelta(
            days=(_new_moon_jde(k) - 69.0 / 86400.0 - 2451545.0)
        )
        d_nm = nm_utc.date()
        ss0 = _makkah_sunset_utc(d_nm)
        first_day = (
            d_nm + timedelta(days=1)
            if (nm_utc < ss0 and _alt_at_utc(ss0, is_moon=True) > 0.13)
            else d_nm + timedelta(days=2)
        )
        starts.append((first_day, hy, hm, _HIJRI_MONTHS_AR[hm - 1]))
    chosen = starts[0]
    for item in starts:
        if d_obj >= item[0]:
            chosen = item
    fd, hy, hm, hname = chosen
    return hy, hm, (d_obj - fd).days + 1, hname


def get_hijri_holiday_note(hm, hd):
    """Return an Arabic holiday/Ramadan note for a Hijri (month, day), or ''."""
    if hm == 9:
        return "العشر الأواخر من رمضان (محتمل ليلة قدر)" if hd >= 21 else "شهر رمضان المبارك"
    if hm == 10 and hd <= 3:
        return "أيام عيد الفطر المبارك"
    if hm == 12 and hd == 9:
        return "يوم عرفة"
    if hm == 12 and 10 <= hd <= 13:
        return "أيام عيد الأضحى المبارك"
    if hm == 1 and hd == 1:
        return "رأس السنة الهجرية"
    if hm == 1 and hd == 10:
        return "يوم عاشوراء"
    return ""


def format_hijri_date_from_iso(iso_date_str, include_suffix=True):
    """Return (hijri_text, holiday_note) computed via pure-Python Umm al-Qura for an ISO date."""
    norm = normalize_iso_date(iso_date_str)
    if not norm:
        return "", ""
    try:
        d_obj = datetime.strptime(norm, "%Y-%m-%d").date()
        hy, hm, hd, hname = greg_to_hijri_makkah(d_obj)
        suffix = " هـ" if include_suffix else ""
        return f"{hd} {hname} {hy}{suffix}", get_hijri_holiday_note(hm, hd)
    except Exception:
        return "", ""


# ==========================================
# 🔐 CACHED GOOGLE CLIENT & MASTER SHEET
# ==========================================
@st.cache_resource
def get_google_client():
    """Return a cached authorized gspread client using Streamlit secrets."""
    creds_dict = dict(st.secrets["gcp_service_account"])
    if "\\n" in creds_dict.get("private_key", ""):
        creds_dict["private_key"] = creds_dict["private_key"].replace("\\n", "\n")
    creds = Credentials.from_service_account_info(creds_dict, scopes=portal_config.SCOPES)
    return gspread.Client(auth=creds)


@st.cache_data(ttl=portal_config.TTL_MEETINGS_DATA)
def get_meetings_data():
    """Load and cache the Master Sheet meeting configuration table."""
    client = get_google_client()
    master_sheet = safe_execute(lambda: client.open_by_key(portal_config.MASTER_SHEET_ID).sheet1)
    df = pd.DataFrame(safe_execute(lambda: master_sheet.get_all_records()))
    if not df.empty and "Meeting Day" in df.columns:
        df["Meeting Day"] = df["Meeting Day"].astype(str).str.strip()
    return df


def get_meeting_info(meetings_data, meeting_day_name):
    """Return the first Master Sheet row matching meeting_day_name, or None."""
    if meetings_data is None or meetings_data.empty or "Meeting Day" not in meetings_data.columns:
        return None
    matches = meetings_data[meetings_data["Meeting Day"] == str(meeting_day_name).strip()]
    if matches.empty:
        return None
    return matches.iloc[0]


def get_sunday_sheet_id(meetings_data):
    """Return the Target Sheet ID configured for Sunday ('الأحد'), or ''."""
    sun_info = get_meeting_info(meetings_data, "الأحد")
    if sun_info is None:
        return ""
    return str(sun_info.get("Target Sheet ID", "")).strip()


def get_wednesday_sheet_id(meetings_data):
    """Return the Target Sheet ID configured for Wednesday ('الأربعاء'), or ''."""
    wed_info = get_meeting_info(meetings_data, "الأربعاء")
    if wed_info is None:
        return ""
    return str(wed_info.get("Target Sheet ID", "")).strip()


# ==========================================
# 📥 ATTENDANCE & REGISTRATION READS
# ==========================================
def _extract_todays_attendees_from_rows(records, today_date_str):
    """Extract raw lowercase and canonical attendee sets for today_date_str from Attendance rows."""
    raw_set = set()
    canon_set = set()
    if not records or len(records) < 2:
        return raw_set, canon_set

    header_row = records[0]
    ts_idx = resolve_column_index_0based(header_row, "timestamp", fallback_idx=0)
    email_idx = resolve_column_index_0based(header_row, "email", fallback_idx=1)

    for row in records[1:]:
        if len(row) > max(ts_idx, email_idx):
            row_time = str(row[ts_idx]).strip()
            row_email = str(row[email_idx]).strip().lower()
            if not row_email or row_email == "nan":
                continue
            matches_today = row_time.startswith(today_date_str)
            if not matches_today:
                parsed_ts = pd.to_datetime(row_time, errors="coerce")
                matches_today = pd.notna(parsed_ts) and parsed_ts.strftime("%Y-%m-%d") == today_date_str
            if matches_today:
                raw_set.add(row_email)
                canon_set.add(canonicalize_email(row_email))
    return raw_set, canon_set


@st.cache_data(ttl=portal_config.TTL_TODAYS_ATTENDEES)
def _fetch_todays_attendees_from_sheet(target_sheet_id, today_date_str):
    """
    Cached lightweight read of the top 150 rows of Attendance (newest rows are always inserted at row 2).
    Never caches transient API errors.
    """
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    attendance_tab = _get_attendance_tab(target_db)
    records = safe_execute(lambda: attendance_tab.get("A1:B150"))
    raw_set, canon_set = _extract_todays_attendees_from_rows(records, today_date_str)
    return raw_set | canon_set


def get_todays_attendees(target_sheet_id, today_date_str):
    """
    Return the union of cached sheet attendees and the live in-process check-in set.
    Avoids invalidating the global read cache on every check-in during the 20-minute rush.
    """
    sheet_id = str(target_sheet_id).strip()
    sheet_set = set(_fetch_todays_attendees_from_sheet(sheet_id, today_date_str))
    with _WRITE_LOCK:
        mem_set = set(_RECORDED_CHECKINS.get((sheet_id, today_date_str), set()))
    return sheet_set | mem_set


@st.cache_data(ttl=portal_config.TTL_REGISTERED_EMAILS)
def get_cached_registered_emails(target_sheet_id):
    """Return a cached list of registered lowercase emails for target_sheet_id."""
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    reg_tab = safe_execute(lambda: target_db.worksheet(portal_config.REGISTRATION_TAB_NAME))
    return _extract_registered_emails_from_tab(reg_tab)


def get_live_registered_emails(target_sheet_id):
    """Bypass cache and return a live list of registered lowercase emails."""
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    reg_tab = safe_execute(lambda: target_db.worksheet(portal_config.REGISTRATION_TAB_NAME))
    return _extract_registered_emails_from_tab(reg_tab)


def get_sunday_member_status(target_sheet_id, email_to_check, max_absences=4):
    """Live check of Sunday Registration membership and absence suspension status (canonical & header-safe)."""
    target_canon = canonicalize_email(email_to_check)
    if not target_canon:
        return {"registered": False, "absences": 0, "is_active": False, "max_absences": int(max_absences)}

    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    reg_tab = safe_execute(lambda: target_db.worksheet(portal_config.REGISTRATION_TAB_NAME))
    values = safe_execute(lambda: reg_tab.get_all_values())
    if not values or len(values) < 2:
        return {"registered": False, "absences": 0, "is_active": False, "max_absences": int(max_absences)}

    header_row = values[0]
    email_idx = resolve_column_index_0based(header_row, "email", fallback_idx=1)
    abs_idx = resolve_column_index_0based(header_row, "absences", fallback_idx=None)

    for row in values[1:]:
        em = str(row[email_idx]).strip().lower() if email_idx is not None and len(row) > email_idx else ""
        if canonicalize_email(em) == target_canon:
            absences = _parse_int(row[abs_idx], 0) if (abs_idx is not None and len(row) > abs_idx) else 0
            return {
                "registered": True,
                "absences": absences,
                "is_active": absences < int(max_absences),
                "max_absences": int(max_absences),
            }

    return {"registered": False, "absences": 0, "is_active": False, "max_absences": int(max_absences)}


# ==========================================
# 📅 SCHEDULE (SUNDAY + WEDNESDAY), CRUCIBLE CONFIG & BOOKINGS READS
# ==========================================
def _parse_schedule_values(values):
    """Parse raw Sunday Schedule worksheet values into normalized dicts with 1-indexed row_num."""
    if not values or len(values) < 2:
        return []

    headers = [str(h).strip() for h in values[0]]
    idx_map = {h: i for i, h in enumerate(headers)}

    def _cell(row_vals, col_name):
        i = idx_map.get(col_name)
        return str(row_vals[i]).strip() if i is not None and i < len(row_vals) else ""

    rows = []
    for r_idx, row_vals in enumerate(values[1:], start=2):
        iso_d = normalize_iso_date(_cell(row_vals, "Date"))
        if not iso_d:
            continue
        rows.append(
            {
                "row_num": r_idx,
                "Date": iso_d,
                "Hijri_Date": _cell(row_vals, "Hijri_Date"),
                "Holiday_Note": _cell(row_vals, "Holiday_Note"),
                "Session_Type": (_cell(row_vals, "Session_Type").upper() or "REGULAR"),
                "Display_Title": _cell(row_vals, "Display_Title"),
                "Reading_Details": _cell(row_vals, "Reading_Details"),
                "Duration": _cell(row_vals, "Duration"),
                "Service_Quarter": _cell(row_vals, "Service_Quarter"),
            }
        )
    rows.sort(key=lambda x: x["Date"])
    return rows


@st.cache_data(ttl=portal_config.TTL_SCHEDULE)
def get_sunday_schedule_records(target_sheet_id):
    """
    Load the flat Sunday Schedule tab with 1-indexed row_num.
    Returns [] ONLY if the tab does not exist yet; transient API errors propagate so they are never cached.
    """
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    try:
        ws = safe_execute(lambda: target_db.worksheet(portal_config.SCHEDULE_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        return []
    values = safe_execute(lambda: ws.get_all_values())
    return _parse_schedule_values(values)


def get_schedule_entry(target_sheet_id, target_date_str):
    """Return the Sunday Schedule row dict for target_date_str (YYYY-MM-DD), or None."""
    norm_target = normalize_iso_date(target_date_str)
    for row in get_sunday_schedule_records(target_sheet_id):
        if row["Date"] == norm_target:
            return row
    return None


def _infer_wednesday_session_type(raw_type, display_title=""):
    """Normalize a Wednesday session type string into a canonical label."""
    combined = f"{raw_type} {display_title}".strip()
    upper = str(raw_type or "").strip().upper()
    if upper in ("CANCELLED", "CANCELED") or "ملغى" in combined or "ملغي" in combined:
        return portal_config.WEDNESDAY_TYPE_CANCELLED
    if upper in ("STEP_WORKSHOP", "WORKSHOP") or "ورشة الخطوات" in combined or "الخطوات" in str(raw_type):
        return portal_config.WEDNESDAY_TYPE_WORKSHOP
    if upper == "WHITE_BOOK" or "الكتاب الأبيض" in combined:
        return portal_config.WEDNESDAY_TYPE_WHITE_BOOK
    if upper == "BIG_BOOK" or "الكتاب الكبير" in combined:
        return portal_config.WEDNESDAY_TYPE_BIG_BOOK
    if upper == "SPECIAL" or "جلسة خاصة" in combined or "خاصة" in str(raw_type):
        return portal_config.WEDNESDAY_TYPE_SPECIAL
    cleaned = str(raw_type or "").strip()
    return cleaned if cleaned else portal_config.WEDNESDAY_TYPE_SPECIAL


def _parse_wednesday_schedule_values(values):
    """Parse raw Wednesday Schedule worksheet values into normalized dicts with 1-indexed row_num."""
    if not values or len(values) < 2:
        return []

    headers = [str(h).strip() for h in values[0]]
    idx_map = {h: i for i, h in enumerate(headers)}

    def _cell(row_vals, col_name):
        i = idx_map.get(col_name)
        return str(row_vals[i]).strip() if i is not None and i < len(row_vals) else ""

    rows = []
    for r_idx, row_vals in enumerate(values[1:], start=2):
        iso_d = normalize_iso_date(_cell(row_vals, "Date"))
        if not iso_d:
            continue
        raw_type = _cell(row_vals, "Session_Type")
        display_title = _cell(row_vals, "Display_Title")
        session_type = _infer_wednesday_session_type(raw_type, display_title)
        if not display_title:
            display_title = portal_config.WEDNESDAY_DEFAULT_TITLES.get(session_type, session_type)
        duration = _cell(row_vals, "Duration") or portal_config.WEDNESDAY_DEFAULT_DURATIONS.get(
            session_type, portal_config.WEDNESDAY_REGULAR_DURATION
        )
        rows.append(
            {
                "row_num": r_idx,
                "Date": iso_d,
                "Hijri_Date": _cell(row_vals, "Hijri_Date"),
                "Holiday_Note": _cell(row_vals, "Holiday_Note"),
                "Session_Type": session_type,
                "Display_Title": display_title,
                "Reading_Details": _cell(row_vals, "Reading_Details"),
                "Duration": duration,
                "Reading_Counter": _parse_int(_cell(row_vals, "Reading_Counter"), 0),
            }
        )
    rows.sort(key=lambda x: x["Date"])
    return rows


def _parse_wednesday_legacy_meetings_values(values):
    """Fallback parser for legacy Wednesday 'Meetings' tab if 'Schedule' tab has not been created yet."""
    if not values or len(values) < 2:
        return []

    rows = []
    for r_idx, row_vals in enumerate(values[1:], start=2):
        if not row_vals:
            continue
        iso_d = normalize_iso_date(row_vals[0] if len(row_vals) > 0 else "")
        if not iso_d:
            continue
        combined_topic = str(row_vals[1]).strip() if len(row_vals) > 1 else ""
        counter_val = _parse_int(row_vals[2] if len(row_vals) > 2 else "", 0)
        duration_val = str(row_vals[3]).strip() if len(row_vals) > 3 else ""

        title_part = combined_topic
        details_part = ""
        for sep in (" — ", ":-", " - "):
            if sep in combined_topic:
                parts = combined_topic.split(sep, 1)
                title_part = parts[0].strip()
                details_part = parts[1].strip()
                break

        session_type = _infer_wednesday_session_type(title_part, combined_topic)
        if not title_part:
            title_part = portal_config.WEDNESDAY_DEFAULT_TITLES.get(session_type, "اجتماع الأربعاء")
        if not duration_val:
            duration_val = portal_config.WEDNESDAY_DEFAULT_DURATIONS.get(
                session_type, portal_config.WEDNESDAY_REGULAR_DURATION
            )

        hijri_str, holiday_note = format_hijri_date_from_iso(iso_d, include_suffix=True)
        rows.append(
            {
                "row_num": r_idx,
                "Date": iso_d,
                "Hijri_Date": hijri_str,
                "Holiday_Note": holiday_note,
                "Session_Type": session_type,
                "Display_Title": title_part,
                "Reading_Details": details_part,
                "Duration": duration_val,
                "Reading_Counter": counter_val,
            }
        )
    rows.sort(key=lambda x: x["Date"])
    return rows


@st.cache_data(ttl=portal_config.TTL_SCHEDULE)
def get_wednesday_schedule_records(target_sheet_id):
    """
    Load Wednesday's flat Schedule tab with 1-indexed row_num (header-safe).
    Falls back to legacy 'Meetings' ONLY on WorksheetNotFound; transient API errors
    propagate uncaught so they are never cached.
    """
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    try:
        ws = safe_execute(lambda: target_db.worksheet(portal_config.WEDNESDAY_SCHEDULE_TAB_NAME))
        values = safe_execute(lambda: ws.get_all_values())
        return _parse_wednesday_schedule_values(values)
    except gspread.exceptions.WorksheetNotFound:
        try:
            legacy_ws = safe_execute(
                lambda: target_db.worksheet(portal_config.WEDNESDAY_LEGACY_MEETINGS_TAB_NAME)
            )
            legacy_values = safe_execute(lambda: legacy_ws.get_all_values())
            return _parse_wednesday_legacy_meetings_values(legacy_values)
        except gspread.exceptions.WorksheetNotFound:
            return []


def get_wednesday_schedule_entry(target_sheet_id, target_date_str):
    """Return the Wednesday Schedule row dict for target_date_str (YYYY-MM-DD), or None."""
    norm_target = normalize_iso_date(target_date_str)
    for row in get_wednesday_schedule_records(target_sheet_id):
        if row["Date"] == norm_target:
            return row
    return None


def _is_special_session(meeting_day, session_type):
    """Return True if a session warrants a special highlight badge in the UI."""
    st_clean = str(session_type or "").strip()
    st_upper = st_clean.upper()
    if meeting_day == "الأحد":
        return st_upper in ("CRUCIBLE", "BUSINESS", "GULF_DAY", "CANCELLED")
    return st_clean in (
        portal_config.WEDNESDAY_TYPE_WORKSHOP,
        portal_config.WEDNESDAY_TYPE_SPECIAL,
        portal_config.WEDNESDAY_TYPE_CANCELLED,
    ) or st_upper in ("STEP_WORKSHOP", "SPECIAL", "CANCELLED")


def _is_cancelled_session(session_type):
    st_clean = str(session_type or "").strip()
    st_upper = st_clean.upper()
    return (
        st_upper in ("CANCELLED", "CANCELED")
        or st_clean == portal_config.WEDNESDAY_TYPE_CANCELLED
        or "ملغى" in st_clean
        or "ملغي" in st_clean
    )


def _resolve_session_badge(meeting_day, session_type):
    st_clean = str(session_type or "").strip()
    if meeting_day == "الأحد":
        return portal_config.SUNDAY_SESSION_LABELS.get(st_clean.upper(), st_clean or "اجتماع الأحد")
    return portal_config.WEDNESDAY_SESSION_LABELS.get(
        st_clean,
        portal_config.WEDNESDAY_SESSION_LABELS.get(st_clean.upper(), st_clean or "اجتماع الأربعاء"),
    )


def get_upcoming_meeting_details(meetings_data, time_state):
    """
    Unified, fail-safe resolver for the next upcoming meeting (Wednesday OR Sunday).
    Uses time_state['next_meeting_day_name'] and time_state['next_meeting_open_dt'].
    Always returns a valid display dict and NEVER raises an exception onto the Front Door.
    """
    day_name = str(time_state.get("next_meeting_day_name", "الأربعاء")).strip()
    if day_name not in portal_config.MEETING_SCHEDULES:
        day_name = "الأربعاء"

    sched_meta = portal_config.MEETING_SCHEDULES[day_name]
    baghdad_tz = portal_config.get_baghdad_tz()

    open_dt = time_state.get("next_meeting_open_dt")
    if open_dt is None:
        open_dt, close_dt, end_dt = portal_config.get_meeting_window_by_day(
            time_state.get("now", datetime.now(baghdad_tz)), day_name
        )
    else:
        if day_name == "الأحد":
            close_dt = time_state.get("sun_close_dt")
            end_dt = time_state.get("sun_end_dt")
        else:
            close_dt = time_state.get("wed_close_dt")
            end_dt = time_state.get("wed_end_dt")

    meeting_date = open_dt.date()
    date_iso = meeting_date.strftime("%Y-%m-%d")
    start_dt = baghdad_tz.localize(datetime.combine(meeting_date, dt_time(*sched_meta["start"])))
    if close_dt is None:
        close_dt = baghdad_tz.localize(datetime.combine(meeting_date, dt_time(*sched_meta["close"])))
    if end_dt is None:
        end_dt = baghdad_tz.localize(datetime.combine(meeting_date, dt_time(*sched_meta["end"])))

    fallback_hijri, fallback_holiday = format_hijri_date_from_iso(date_iso, include_suffix=True)

    result = {
        "day_name": day_name,
        "meeting_title": sched_meta["title"],
        "date_iso": date_iso,
        "open_dt": open_dt,
        "start_dt": start_dt,
        "close_dt": close_dt,
        "end_dt": end_dt,
        "hijri_date": fallback_hijri,
        "holiday_note": fallback_holiday,
        "session_type": "REGULAR",
        "session_badge": sched_meta["title"],
        "display_title": sched_meta["title"],
        "reading_details": "",
        "duration": portal_config.WEDNESDAY_REGULAR_DURATION if day_name == "الأربعاء" else "90 دقيقة",
        "is_special": False,
        "is_cancelled": False,
        "is_fallback": True,
        "error": "",
    }

    try:
        sheet_id = (
            get_sunday_sheet_id(meetings_data)
            if day_name == "الأحد"
            else get_wednesday_sheet_id(meetings_data)
        )
        if not sheet_id:
            return result

        entry = (
            get_schedule_entry(sheet_id, date_iso)
            if day_name == "الأحد"
            else get_wednesday_schedule_entry(sheet_id, date_iso)
        )
        if not entry:
            return result

        s_type = entry.get("Session_Type") or "REGULAR"
        hijri_val = str(entry.get("Hijri_Date", "")).strip() or fallback_hijri
        if hijri_val and "هـ" not in hijri_val:
            hijri_val = f"{hijri_val} هـ"

        result.update(
            {
                "hijri_date": hijri_val,
                "holiday_note": str(entry.get("Holiday_Note", "")).strip() or fallback_holiday,
                "session_type": s_type,
                "session_badge": _resolve_session_badge(day_name, s_type),
                "display_title": str(entry.get("Display_Title", "")).strip() or sched_meta["title"],
                "reading_details": str(entry.get("Reading_Details", "")).strip(),
                "duration": str(entry.get("Duration", "")).strip() or result["duration"],
                "is_special": _is_special_session(day_name, s_type),
                "is_cancelled": _is_cancelled_session(s_type),
                "is_fallback": False,
            }
        )
    except Exception as exc:
        result["error"] = str(exc)

    return result


def get_combined_schedule_records(meetings_data, year=None):
    """
    Merge Sunday and Wednesday schedules into a unified chronological list for the member
    Schedule viewer. Gracefully isolates errors per sheet so one unavailable sheet never
    hides the other. Returns {"records": list[dict], "warnings": list[str]}.
    """
    combined = []
    warnings = []
    year_prefix = f"{int(year)}-" if year else ""

    sources = [
        ("الأربعاء", get_wednesday_sheet_id(meetings_data), get_wednesday_schedule_records),
        ("الأحد", get_sunday_sheet_id(meetings_data), get_sunday_schedule_records),
    ]

    for day_name, sheet_id, loader_fn in sources:
        if not sheet_id:
            warnings.append(f"تعذر العثور على معرف شيت {day_name} في الملف الرئيسي.")
            continue
        sched_meta = portal_config.MEETING_SCHEDULES[day_name]
        open_str = portal_config.format_arabic_12h(*sched_meta["open"])
        start_str = portal_config.format_arabic_12h(*sched_meta["start"])
        close_str = portal_config.format_arabic_12h(*sched_meta["close"])

        try:
            rows = loader_fn(sheet_id)
        except Exception as exc:
            warnings.append(f"تعذر تحميل جدول {day_name} حالياً: {exc}")
            continue

        for r in rows:
            iso_d = r.get("Date", "")
            if not iso_d:
                continue
            if year_prefix and not iso_d.startswith(year_prefix):
                continue

            s_type = r.get("Session_Type") or "REGULAR"
            hijri_val = str(r.get("Hijri_Date", "")).strip()
            holiday_val = str(r.get("Holiday_Note", "")).strip()
            if not hijri_val:
                fb_hijri, fb_holiday = format_hijri_date_from_iso(iso_d, include_suffix=True)
                hijri_val = fb_hijri
                if not holiday_val:
                    holiday_val = fb_holiday
            elif "هـ" not in hijri_val:
                hijri_val = f"{hijri_val} هـ"

            combined.append(
                {
                    "Date": iso_d,
                    "Hijri_Date": hijri_val,
                    "Holiday_Note": holiday_val,
                    "Meeting_Day": day_name,
                    "Meeting_Title": sched_meta["title"],
                    "Session_Type": s_type,
                    "Session_Badge": _resolve_session_badge(day_name, s_type),
                    "Display_Title": str(r.get("Display_Title", "")).strip() or sched_meta["title"],
                    "Reading_Details": str(r.get("Reading_Details", "")).strip(),
                    "Duration": str(r.get("Duration", "")).strip() or "90 دقيقة",
                    "Open_Time_Baghdad": open_str,
                    "Start_Time_Baghdad": start_str,
                    "Close_Time_Baghdad": close_str,
                    "Is_Special": _is_special_session(day_name, s_type),
                    "Is_Cancelled": _is_cancelled_session(s_type),
                    "Service_Quarter": str(r.get("Service_Quarter", "")).strip(),
                    "Reading_Counter": r.get("Reading_Counter", 0),
                }
            )

    combined.sort(key=lambda item: (item["Date"], 0 if item["Meeting_Day"] == "الأربعاء" else 1))
    return {"records": combined, "warnings": warnings}


def get_upcoming_and_previous_crucible(schedule_records, today_date_str):
    """Return (next_crucible_dict_or_None, prev_crucible_date_str_or_None)."""
    norm_today = normalize_iso_date(today_date_str)
    crucibles = [r for r in schedule_records if r.get("Session_Type") == "CRUCIBLE"]
    crucibles.sort(key=lambda x: x["Date"])

    upcoming = [r for r in crucibles if r["Date"] >= norm_today]
    next_crucible = upcoming[0] if upcoming else None
    ref_date = next_crucible["Date"] if next_crucible else norm_today

    previous = [r["Date"] for r in crucibles if r["Date"] < ref_date]
    prev_crucible_date = previous[-1] if previous else None
    return next_crucible, prev_crucible_date


@st.cache_data(ttl=portal_config.TTL_CRUCIBLE_CONFIG)
def load_crucible_config(target_sheet_id):
    """
    Read key-value pairs from Crucible_Config merged over portal_config.CRUCIBLE_DEFAULTS.
    Supports optional per-date PARALLEL_LINK_OVERRIDE alongside OVERRIDE_FOR_DATE.
    Returns defaults ONLY if tab is missing; transient API errors propagate so they are never cached.
    """
    cfg = dict(portal_config.CRUCIBLE_DEFAULTS)
    cfg.setdefault("PARALLEL_LINK_OVERRIDE", "")
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    try:
        ws = safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_CONFIG_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        return cfg

    values = safe_execute(lambda: ws.get_all_values())
    if not values or len(values) < 2:
        return cfg

    int_keys = {
        "MAX_SPEAKERS_TOTAL",
        "MIN_EVALUATORS_1Y",
        "MAX_SPEAKERS_6M",
        "MAX_LISTENERS",
        "BOOKING_OPEN_DAYS_BEFORE",
        "CRUCIBLE_PART_MINUTES",
    }
    bool_keys = {"ALLOW_FOLLOWUP_TRACK", "PARALLEL_ZOOM_ENABLED"}

    for row in values[1:]:
        key = str(row[0]).strip() if len(row) > 0 else ""
        if not key:
            continue
        val = row[1] if len(row) > 1 else ""
        if key in int_keys:
            cfg[key] = _parse_int(val, cfg.get(key, 0))
        elif key in bool_keys:
            cfg[key] = _parse_bool(val, cfg.get(key, False))
        else:
            cleaned = str(val).strip() if val is not None else ""
            if key == "OVERRIDE_FOR_DATE":
                cfg[key] = normalize_iso_date(cleaned) if cleaned else ""
            elif cleaned or key in (
                "OVERRIDE_FOR_DATE",
                "MEET_LINK_1_OVERRIDE",
                "MEET_LINK_2_OVERRIDE",
                "PARALLEL_LINK_OVERRIDE",
                "CRUCIBLE_GUIDE_URL",
            ):
                cfg[key] = cleaned
    return cfg


def _parse_bookings_values(values):
    """Parse raw Crucible_Bookings worksheet values into normalized dicts with 1-indexed row_num."""
    if not values or len(values) < 2:
        return []

    headers = [str(h).strip() for h in values[0]]
    idx_map = {h: i for i, h in enumerate(headers)}

    def _cell(row_vals, col_name):
        i = idx_map.get(col_name)
        return str(row_vals[i]).strip() if i is not None and i < len(row_vals) else ""

    rows = []
    for r_idx, row_vals in enumerate(values[1:], start=2):
        c_date = normalize_iso_date(_cell(row_vals, "Crucible_Date"))
        em = _cell(row_vals, "Email").lower()
        if not c_date and not em:
            continue
        rows.append(
            {
                "row_num": r_idx,
                "Crucible_Date": c_date,
                "Timestamp": _cell(row_vals, "Timestamp"),
                "Email": em,
                "Member_Name": _cell(row_vals, "Member_Name"),
                "Role": _cell(row_vals, "Role").upper(),
                "Priority": _cell(row_vals, "Priority").upper(),
                "Status": _cell(row_vals, "Status").upper(),
                "Notes": _cell(row_vals, "Notes"),
            }
        )
    return rows


def get_live_crucible_bookings_records(target_sheet_id):
    """Uncached live read of Crucible_Bookings (used right before writes to prevent race conditions)."""
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    try:
        ws = safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_BOOKINGS_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        return []
    values = safe_execute(lambda: ws.get_all_values())
    return _parse_bookings_values(values)


@st.cache_data(ttl=portal_config.TTL_CRUCIBLE_BOOKINGS)
def get_crucible_bookings_records(target_sheet_id):
    """Cached read of Crucible_Bookings (never caches transient API errors)."""
    return get_live_crucible_bookings_records(target_sheet_id)


def get_previous_crucible_confirmed_speakers(all_bookings, prev_crucible_date):
    """Return set of lowercase emails who were CONFIRMED speakers in the previous Crucible."""
    if not prev_crucible_date:
        return set()
    return {
        b["Email"]
        for b in all_bookings
        if b["Crucible_Date"] == prev_crucible_date
        and b["Role"] in ("SPEAKER_1Y", "SPEAKER_6M")
        and b["Status"] == "CONFIRMED"
        and b["Email"]
    }


def evaluate_crucible_allocation(
    bookings_for_date,
    prev_speakers_set,
    crucible_cfg,
    include_p2_promotion=False,
):
    """
    Seat allocation engine shared by the member booking portal and Admin preview.
    - include_p2_promotion=False (LIVE BOOKING MODE): P2 speakers remain in p2_waitlist so they
      NEVER block Priority-1 newcomers from claiming open speaker seats before 7:00 PM Sunday.
    - include_p2_promotion=True (7:00 PM DISPATCH PREVIEW): Mirrors sunday_crucible.py by promoting
      P2 speakers into any remaining open speaker seats.
    """
    max_speakers_total = int(crucible_cfg.get("MAX_SPEAKERS_TOTAL", 5))
    min_evaluators_1y = int(crucible_cfg.get("MIN_EVALUATORS_1Y", 3))
    max_speakers_6m = int(crucible_cfg.get("MAX_SPEAKERS_6M", 2))
    max_listeners = int(crucible_cfg.get("MAX_LISTENERS", 10))
    allow_followup = bool(crucible_cfg.get("ALLOW_FOLLOWUP_TRACK", True))
    effective_max_6m = min(max_speakers_6m, max(0, max_speakers_total - min_evaluators_1y))

    prev_canon_set = {canonicalize_email(e) for e in (prev_speakers_set or set())}

    active_rows = []
    for r in bookings_for_date:
        st_val = str(r.get("Status", "")).strip().upper()
        if st_val == "CANCELLED":
            continue
        em = str(r.get("Email", "")).strip().lower()
        role = str(r.get("Role", "")).strip().upper()
        if not em or "@" not in em or role not in ("SPEAKER_1Y", "SPEAKER_6M", "LISTENER", "FOLLOWUP"):
            continue
        em_canon = canonicalize_email(em)
        prio = str(r.get("Priority", "")).strip().upper()
        if role in ("SPEAKER_1Y", "SPEAKER_6M"):
            prio = "P2" if (em_canon in prev_canon_set or prio == "P2") else "P1"
        else:
            prio = "P1"
        item = dict(r)
        item["Email"] = em
        item["_canon"] = em_canon
        item["Role"] = role
        item["computed_priority"] = prio
        active_rows.append(item)

    role_precedence = {"SPEAKER_1Y": 0, "SPEAKER_6M": 1, "LISTENER": 2}
    followup_seen = set()
    main_by_canon = {}
    deduped_followup = []

    for item in active_rows:
        if item["Role"] == "FOLLOWUP":
            if item["_canon"] not in followup_seen:
                followup_seen.add(item["_canon"])
                deduped_followup.append(item)
        else:
            existing = main_by_canon.get(item["_canon"])
            if existing is None:
                main_by_canon[item["_canon"]] = item
            elif role_precedence[item["Role"]] < role_precedence[existing["Role"]]:
                main_by_canon[item["_canon"]] = item

    deduped_main = list(main_by_canon.values())

    def _sort_key(item):
        return (0 if item["computed_priority"] == "P1" else 1, item["row_num"])

    cand_1y = sorted([x for x in deduped_main if x["Role"] == "SPEAKER_1Y"], key=_sort_key)
    cand_6m = sorted([x for x in deduped_main if x["Role"] == "SPEAKER_6M"], key=_sort_key)
    cand_listeners = sorted([x for x in deduped_main if x["Role"] == "LISTENER"], key=_sort_key)
    cand_followup = sorted(deduped_followup, key=_sort_key)

    if include_p2_promotion:
        eligible_1y = cand_1y
        eligible_6m = cand_6m
    else:
        eligible_1y = [x for x in cand_1y if x["computed_priority"] == "P1"]
        eligible_6m = [x for x in cand_6m if x["computed_priority"] == "P1"]

    confirmed_1y = []
    confirmed_6m = []
    confirmed_canons_main = set()

    for item in eligible_1y:
        if len(confirmed_1y) < min_evaluators_1y and (len(confirmed_1y) + len(confirmed_6m)) < max_speakers_total:
            confirmed_1y.append(item)
            confirmed_canons_main.add(item["_canon"])

    leftover_speakers = [x for x in eligible_1y if x["_canon"] not in confirmed_canons_main] + [
        x for x in eligible_6m if x["_canon"] not in confirmed_canons_main
    ]
    leftover_speakers.sort(key=_sort_key)

    for item in leftover_speakers:
        if len(confirmed_1y) + len(confirmed_6m) >= max_speakers_total:
            break
        if item["_canon"] in confirmed_canons_main:
            continue
        if item["Role"] == "SPEAKER_6M":
            if len(confirmed_6m) < effective_max_6m:
                confirmed_6m.append(item)
                confirmed_canons_main.add(item["_canon"])
        else:
            confirmed_1y.append(item)
            confirmed_canons_main.add(item["_canon"])

    confirmed_listeners = []
    for item in cand_listeners:
        if item["_canon"] in confirmed_canons_main:
            continue
        if len(confirmed_listeners) < max_listeners:
            confirmed_listeners.append(item)
            confirmed_canons_main.add(item["_canon"])

    confirmed_followup = cand_followup if allow_followup else []

    confirmed_row_nums = {
        x["row_num"] for x in (confirmed_1y + confirmed_6m + confirmed_listeners + confirmed_followup)
    }

    p2_waitlist = [
        x for x in (cand_1y + cand_6m)
        if x["computed_priority"] == "P2" and x["row_num"] not in confirmed_row_nums
    ]
    waitlist_rows = [x for x in (deduped_main + deduped_followup) if x["row_num"] not in confirmed_row_nums]

    total_confirmed_speakers = len(confirmed_1y) + len(confirmed_6m)
    speaker_seats_left_total = max(0, max_speakers_total - total_confirmed_speakers)
    speaker_seats_left_6m = min(speaker_seats_left_total, max(0, effective_max_6m - len(confirmed_6m)))
    listener_seats_left = max(0, max_listeners - len(confirmed_listeners))

    computed_status_by_row = {
        x["row_num"]: ("CONFIRMED" if x["row_num"] in confirmed_row_nums else "WAITLIST")
        for x in (deduped_main + deduped_followup)
    }

    return {
        "confirmed_1y": confirmed_1y,
        "confirmed_6m": confirmed_6m,
        "confirmed_listeners": confirmed_listeners,
        "confirmed_followup": confirmed_followup,
        "p2_waitlist": p2_waitlist,
        "waitlist": waitlist_rows,
        "computed_status_by_row": computed_status_by_row,
        "effective_max_6m": effective_max_6m,
        "total_confirmed_speakers": total_confirmed_speakers,
        "speaker_seats_left_total": speaker_seats_left_total,
        "speaker_seats_left_6m": speaker_seats_left_6m,
        "listener_seats_left": listener_seats_left,
        "is_speakers_full": speaker_seats_left_total == 0,
        "is_6m_locked": speaker_seats_left_6m == 0,
        "is_listeners_full": listener_seats_left == 0,
    }


# ==========================================
# ✍️ CHECK-IN, REGISTRATION & CRUCIBLE WRITES (DEDUPLICATED & QUOTA-SAFE)
# ==========================================
def record_attendance_checkin(target_sheet_id, user_email, baghdad_tz):
    """
    Record a member's check-in timestamp ONCE per day (Option A: stops duplicate rows while
    keeping Re-join seamless and protecting Google Sheets quota during rush hour).
    Returns True if a new row was written, False if already checked in today.
    """
    sheet_id = str(target_sheet_id).strip()
    clean_email = str(user_email or "").strip().lower()
    canon_email = canonicalize_email(clean_email)
    now_bg = datetime.now(baghdad_tz)
    today_date_str = now_bg.strftime("%Y-%m-%d")
    baghdad_time = now_bg.strftime("%Y-%m-%d %H:%M:%S")
    bucket_key = (sheet_id, today_date_str)

    with _WRITE_LOCK:
        _prune_old_checkin_cache(today_date_str)
        mem_set = _RECORDED_CHECKINS.setdefault(bucket_key, set())

        # Fast-path: already recorded in this server process today -> 0 Sheets API calls!
        if canon_email in mem_set or clean_email in mem_set:
            return False

        client = get_google_client()
        target_db = safe_execute(lambda: client.open_by_key(sheet_id))
        attendance_tab = _get_attendance_tab(target_db)

        # Lightweight live check of top 150 rows (newest rows are always at row 2)
        recent_rows = safe_execute(lambda: attendance_tab.get("A1:B150"))
        raw_today, canon_today = _extract_todays_attendees_from_rows(recent_rows, today_date_str)
        mem_set.update(raw_today)
        mem_set.update(canon_today)

        if canon_email in canon_today or clean_email in raw_today:
            return False

        safe_execute(lambda: attendance_tab.insert_row([baghdad_time, clean_email], index=2, value_input_option="RAW"))
        mem_set.add(clean_email)
        mem_set.add(canon_email)
        return True


def register_member_email(target_sheet_id, user_email, baghdad_tz):
    """
    Atomically verify and insert a new member into Registration (serialized via _WRITE_LOCK
    with canonical Gmail duplicate check).
    Returns dict: {"registered": bool, "already_exists": bool, "email": str}.
    """
    sheet_id = str(target_sheet_id).strip()
    clean_email = str(user_email or "").strip().lower()
    canon_email = canonicalize_email(clean_email)

    with _WRITE_LOCK:
        client = get_google_client()
        target_db = safe_execute(lambda: client.open_by_key(sheet_id))
        reg_tab = safe_execute(lambda: target_db.worksheet(portal_config.REGISTRATION_TAB_NAME))

        existing_emails = _extract_registered_emails_from_tab(reg_tab)
        if any(canonicalize_email(e) == canon_email for e in existing_emails):
            return {"registered": False, "already_exists": True, "email": clean_email}

        now_bg = datetime.now(baghdad_tz)
        baghdad_time = (
            f"{now_bg.month}/{now_bg.day}/{now_bg.year} "
            f"{now_bg.hour}:{now_bg.minute:02d}:{now_bg.second:02d}"
        )

        safe_execute(
            lambda: reg_tab.insert_row(
                [baghdad_time, clean_email, portal_config.LEGAL_ADULT_PLEDGE_RECORD, 0],
                index=2,
                value_input_option="USER_ENTERED",
            )
        )
        get_cached_registered_emails.clear()
        return {"registered": True, "already_exists": False, "email": clean_email}


def _ensure_crucible_bookings_tab(target_db):
    try:
        return safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_BOOKINGS_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        ws = safe_execute(
            lambda: target_db.add_worksheet(
                title=portal_config.CRUCIBLE_BOOKINGS_TAB_NAME,
                rows=500,
                cols=len(portal_config.CRUCIBLE_BOOKINGS_HEADERS),
            )
        )
        _update_range_compat(ws, "A1:H1", [portal_config.CRUCIBLE_BOOKINGS_HEADERS], value_input_option="RAW")
        return ws


def submit_crucible_booking(
    target_sheet_id,
    crucible_date,
    email,
    member_name,
    role,
    priority,
    status,
    notes,
    baghdad_tz,
):
    """
    Append a Crucible booking at the bottom of Crucible_Bookings (serialized via _WRITE_LOCK
    to preserve FCFS row_num ordering). Uses RAW input so YYYY-MM-DD remains plain text.
    """
    with _WRITE_LOCK:
        client = get_google_client()
        target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
        ws = _ensure_crucible_bookings_tab(target_db)

        now_str = datetime.now(baghdad_tz).strftime("%Y-%m-%d %H:%M:%S")
        row_values = [
            normalize_iso_date(crucible_date),
            now_str,
            str(email).strip().lower(),
            str(member_name or "").strip(),
            str(role).strip().upper(),
            str(priority).strip().upper(),
            str(status).strip().upper(),
            str(notes or "").strip()[:250],
        ]
        safe_execute(lambda: ws.append_row(row_values, value_input_option="RAW"))
        get_crucible_bookings_records.clear()


def cancel_crucible_booking(target_sheet_id, crucible_date, email, role=None):
    """
    Mark matching active booking row(s) as CANCELLED (audit-safe, never deletes rows).
    Returns number of rows updated.
    """
    norm_date = normalize_iso_date(crucible_date)
    target_canon = canonicalize_email(email)
    target_role = str(role).strip().upper() if role else None

    with _WRITE_LOCK:
        client = get_google_client()
        target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
        try:
            ws = safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_BOOKINGS_TAB_NAME))
        except gspread.exceptions.WorksheetNotFound:
            return 0

        values = safe_execute(lambda: ws.get_all_values())
        if not values or len(values) < 2:
            return 0

        headers = [str(h).strip() for h in values[0]]
        if "Status" not in headers or "Email" not in headers or "Crucible_Date" not in headers:
            return 0

        d_idx = headers.index("Crucible_Date")
        e_idx = headers.index("Email")
        r_idx = headers.index("Role") if "Role" in headers else None
        s_idx = headers.index("Status")

        cells = []
        for row_num, row_vals in enumerate(values[1:], start=2):
            b_date = normalize_iso_date(row_vals[d_idx] if d_idx < len(row_vals) else "")
            b_email = (row_vals[e_idx] if e_idx < len(row_vals) else "").strip().lower()
            b_role = (row_vals[r_idx] if r_idx is not None and r_idx < len(row_vals) else "").strip().upper()
            b_status = (row_vals[s_idx] if s_idx < len(row_vals) else "").strip().upper()

            if b_date == norm_date and canonicalize_email(b_email) == target_canon and b_status != "CANCELLED":
                if target_role is None or b_role == target_role:
                    cells.append(gspread.Cell(row=row_num, col=s_idx + 1, value="CANCELLED"))

        if cells:
            safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
            get_crucible_bookings_records.clear()
        return len(cells)


# ==========================================
# 🛠️ ADMIN SUNDAY SCHEDULE & CRUCIBLE WRITERS
# ==========================================
def _ensure_schedule_tab(target_db):
    try:
        return safe_execute(lambda: target_db.worksheet(portal_config.SCHEDULE_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        ws = safe_execute(
            lambda: target_db.add_worksheet(
                title=portal_config.SCHEDULE_TAB_NAME,
                rows=500,
                cols=len(portal_config.SCHEDULE_HEADERS),
            )
        )
        _update_range_compat(ws, "A1:H1", [portal_config.SCHEDULE_HEADERS], value_input_option="RAW")
        return ws


def update_schedule_row_by_date(target_sheet_id, target_date_str, session_type, display_title, reading_details, duration):
    """
    Live-locate the Sunday Schedule row matching target_date_str and update Session_Type, Display_Title,
    Reading_Details, and Duration by header name (immune to shifted rows or reordered columns).
    """
    norm_date = normalize_iso_date(target_date_str)
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = _ensure_schedule_tab(target_db)
    values = safe_execute(lambda: ws.get_all_values())
    if not values or len(values) < 2:
        raise ValueError("تبويب Schedule فارغ.")

    headers = [str(h).strip() for h in values[0]]
    required_cols = ["Date", "Session_Type", "Display_Title", "Reading_Details", "Duration"]
    for col in required_cols:
        if col not in headers:
            raise ValueError(f"العمود الأساسي '{col}' غير موجود في تبويب Schedule.")

    d_idx = headers.index("Date")
    target_row_num = None
    for r_num, row_vals in enumerate(values[1:], start=2):
        if d_idx < len(row_vals) and normalize_iso_date(row_vals[d_idx]) == norm_date:
            target_row_num = r_num
            break

    if target_row_num is None:
        raise ValueError(f"لم يتم العثور على التاريخ {norm_date} في تبويب Schedule.")

    updates = {
        "Session_Type": str(session_type).strip().upper(),
        "Display_Title": str(display_title).strip(),
        "Reading_Details": str(reading_details).strip(),
        "Duration": str(duration).strip(),
    }
    cells = [
        gspread.Cell(row=target_row_num, col=headers.index(col_name) + 1, value=val)
        for col_name, val in updates.items()
    ]
    safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
    get_sunday_schedule_records.clear()


def _migrate_crucible_bookings_dates(target_db, date_swap_map):
    """
    Atomically remap Crucible_Date values in Crucible_Bookings using an explicit dict
    (e.g. {'2027-02-21': '2027-02-28', '2027-02-28': '2027-02-21'}).
    """
    if not date_swap_map:
        return 0
    try:
        ws = safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_BOOKINGS_TAB_NAME))
        values = safe_execute(lambda: ws.get_all_values())
    except gspread.exceptions.WorksheetNotFound:
        return 0

    if not values or len(values) < 2:
        return 0

    headers = [str(h).strip() for h in values[0]]
    if "Crucible_Date" not in headers or "Status" not in headers:
        return 0

    d_idx = headers.index("Crucible_Date")
    s_idx = headers.index("Status")
    cells = []
    for r_num, row_vals in enumerate(values[1:], start=2):
        b_date = normalize_iso_date(row_vals[d_idx] if d_idx < len(row_vals) else "")
        b_status = (row_vals[s_idx] if s_idx < len(row_vals) else "").strip().upper()
        if b_status != "CANCELLED" and b_date in date_swap_map:
            cells.append(gspread.Cell(row=r_num, col=d_idx + 1, value=date_swap_map[b_date]))

    if cells:
        safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
        get_crucible_bookings_records.clear()
    return len(cells)


def swap_schedule_weeks_by_dates(target_sheet_id, date_a_str, date_b_str):
    """
    Live-locate two Sunday Schedule dates and atomically swap Session_Type, Display_Title,
    Reading_Details, and Duration by header name (dates/Hijri/holiday notes stay anchored).
    Automatically migrates active Crucible bookings if either date is CRUCIBLE.
    Returns number of migrated booking rows.
    """
    date_a = normalize_iso_date(date_a_str)
    date_b = normalize_iso_date(date_b_str)
    if not date_a or not date_b or date_a == date_b:
        raise ValueError("يجب اختيار تاريخين مختلفين للتبديل.")

    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = _ensure_schedule_tab(target_db)
    values = safe_execute(lambda: ws.get_all_values())
    if not values or len(values) < 2:
        raise ValueError("تبويب Schedule فارغ.")

    headers = [str(h).strip() for h in values[0]]
    swap_cols = ["Session_Type", "Display_Title", "Reading_Details", "Duration"]
    for col in ["Date"] + swap_cols:
        if col not in headers:
            raise ValueError(f"العمود الأساسي '{col}' غير موجود في تبويب Schedule.")

    d_idx = headers.index("Date")
    found = {}
    for r_num, row_vals in enumerate(values[1:], start=2):
        row_date = normalize_iso_date(row_vals[d_idx] if d_idx < len(row_vals) else "")
        if row_date in (date_a, date_b):
            found[row_date] = {
                "row_num": r_num,
                **{
                    col: (row_vals[headers.index(col)].strip() if headers.index(col) < len(row_vals) else "")
                    for col in swap_cols
                },
            }

    if date_a not in found or date_b not in found:
        raise ValueError("تعذر العثور على أحد التاريخين في تبويب Schedule.")

    row_a = found[date_a]
    row_b = found[date_b]

    cells = []
    for col in swap_cols:
        c_idx = headers.index(col) + 1
        cells.append(gspread.Cell(row=row_a["row_num"], col=c_idx, value=row_b[col]))
        cells.append(gspread.Cell(row=row_b["row_num"], col=c_idx, value=row_a[col]))

    safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
    get_sunday_schedule_records.clear()

    type_a = row_a["Session_Type"].upper()
    type_b = row_b["Session_Type"].upper()
    swap_map = {}
    if type_a == "CRUCIBLE" and type_b != "CRUCIBLE":
        swap_map[date_a] = date_b
    elif type_b == "CRUCIBLE" and type_a != "CRUCIBLE":
        swap_map[date_b] = date_a
    elif type_a == "CRUCIBLE" and type_b == "CRUCIBLE":
        swap_map[date_a] = date_b
        swap_map[date_b] = date_a

    return _migrate_crucible_bookings_dates(target_db, swap_map)


# Exact approved 52-week fellowship cycle (13 STEP_1, 13 STEP_10, 11 CRUCIBLE, 10 LITERATURE, 4 BUSINESS, 1 GULF_DAY)
_CYCLE_52_PATTERN = [
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "BUSINESS",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "BUSINESS",
    "STEP_1", "STEP_10", "GULF_DAY",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "BUSINESS",
    "STEP_10", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "BUSINESS",
]


def build_year_schedule_rows(start_sunday, weeks_count=52):
    """Build pure list-of-lists Sunday Schedule rows starting on start_sunday with Umm al-Qura Hijri dates."""
    if start_sunday.weekday() != 6:
        raise ValueError("تاريخ البداية يجب أن يكون يوم أحد.")

    business_names = ["اجتماع العمل الأول", "اجتماع العمل الثاني", "اجتماع العمل الثالث", "اجتماع العمل الرابع"]
    business_idx = 0
    rows = []

    for i in range(int(weeks_count)):
        d_obj = start_sunday + timedelta(days=7 * i)
        hy, hm, hd, hname = greg_to_hijri_makkah(d_obj)
        hijri_str = f"{hd} {hname} {hy}"
        holiday_note = get_hijri_holiday_note(hm, hd)
        stype = _CYCLE_52_PATTERN[i % len(_CYCLE_52_PATTERN)]

        if stype == "BUSINESS":
            title = business_names[business_idx % len(business_names)]
            business_idx += 1
        else:
            title = portal_config.SUNDAY_DEFAULT_TITLES[stype]

        reading = portal_config.SUNDAY_DEFAULT_READINGS[stype]
        duration = "ساعتان (120 دقيقة)" if stype == "CRUCIBLE" else "المدة الاعتيادية"
        quarter = f"Q{((i % 52) // 13) + 1}"

        rows.append([
            d_obj.strftime("%Y-%m-%d"),
            hijri_str,
            holiday_note,
            stype,
            title,
            reading,
            duration,
            quarter,
        ])
    return rows


def generate_next_year_schedule(target_sheet_id, start_sunday_date=None, weeks_count=52):
    """
    Append the next 52-week cycle to the Sunday Schedule tab without touching past archives.
    Performs a live read first to guarantee no duplicate dates.
    Returns (rows_added: int, start_iso: str, end_iso: str).
    """
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = _ensure_schedule_tab(target_db)
    existing = _parse_schedule_values(safe_execute(lambda: ws.get_all_values()))
    existing_dates = {r["Date"] for r in existing}

    if start_sunday_date is None:
        if existing:
            latest_d = datetime.strptime(existing[-1]["Date"], "%Y-%m-%d").date()
            start_sunday_date = latest_d + timedelta(days=7)
        else:
            start_sunday_date = date(2027, 1, 3)

    if start_sunday_date.weekday() != 6:
        days_to_sunday = (6 - start_sunday_date.weekday()) % 7
        start_sunday_date = start_sunday_date + timedelta(days=days_to_sunday)

    new_rows = [
        r for r in build_year_schedule_rows(start_sunday_date, weeks_count=weeks_count)
        if r[0] not in existing_dates
    ]
    if not new_rows:
        return 0, "", ""

    safe_execute(lambda: ws.append_rows(new_rows, value_input_option="RAW"))
    get_sunday_schedule_records.clear()
    return len(new_rows), new_rows[0][0], new_rows[-1][0]


# ==========================================
# 📖 ADMIN WEDNESDAY SCHEDULE WRITERS & 52-WEEK PATTERN GENERATOR
# ==========================================
def _ensure_wednesday_schedule_tab(target_db):
    """Return Wednesday's flat Schedule worksheet, creating it with clean headers if missing."""
    try:
        return safe_execute(lambda: target_db.worksheet(portal_config.WEDNESDAY_SCHEDULE_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        ws = safe_execute(
            lambda: target_db.add_worksheet(
                title=portal_config.WEDNESDAY_SCHEDULE_TAB_NAME,
                rows=500,
                cols=len(portal_config.WEDNESDAY_SCHEDULE_HEADERS),
            )
        )
        _update_range_compat(ws, "A1:H1", [portal_config.WEDNESDAY_SCHEDULE_HEADERS], value_input_option="RAW")
        return ws


def update_wednesday_schedule_row_by_date(
    target_sheet_id,
    target_date_str,
    session_type,
    display_title,
    reading_details,
    duration,
    holiday_note=None,
):
    """
    Live-locate the Wednesday Schedule row matching target_date_str and update Session_Type,
    Display_Title, Reading_Details, Duration (and optional Holiday_Note) strictly by header name.
    """
    norm_date = normalize_iso_date(target_date_str)
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = _ensure_wednesday_schedule_tab(target_db)
    values = safe_execute(lambda: ws.get_all_values())
    if not values or len(values) < 2:
        raise ValueError("تبويب Schedule في شيت الأربعاء فارغ.")

    headers = [str(h).strip() for h in values[0]]
    required_cols = ["Date", "Session_Type", "Display_Title", "Reading_Details", "Duration"]
    for col in required_cols:
        if col not in headers:
            raise ValueError(f"العمود الأساسي '{col}' غير موجود في تبويب Schedule للأربعاء.")

    d_idx = headers.index("Date")
    target_row_num = None
    for r_num, row_vals in enumerate(values[1:], start=2):
        if d_idx < len(row_vals) and normalize_iso_date(row_vals[d_idx]) == norm_date:
            target_row_num = r_num
            break

    if target_row_num is None:
        raise ValueError(f"لم يتم العثور على التاريخ {norm_date} في تبويب Schedule للأربعاء.")

    updates = {
        "Session_Type": str(session_type).strip(),
        "Display_Title": str(display_title).strip(),
        "Reading_Details": str(reading_details).strip(),
        "Duration": str(duration).strip(),
    }
    if holiday_note is not None and "Holiday_Note" in headers:
        updates["Holiday_Note"] = str(holiday_note).strip()

    cells = [
        gspread.Cell(row=target_row_num, col=headers.index(col_name) + 1, value=val)
        for col_name, val in updates.items()
    ]
    safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
    get_wednesday_schedule_records.clear()


def swap_wednesday_schedule_weeks_by_dates(target_sheet_id, date_a_str, date_b_str):
    """
    Live-locate two Wednesday Schedule dates and atomically swap Session_Type, Display_Title,
    Reading_Details, and Duration by header name (Gregorian Date, Hijri_Date, Holiday_Note,
    and Reading_Counter stay anchored).
    """
    date_a = normalize_iso_date(date_a_str)
    date_b = normalize_iso_date(date_b_str)
    if not date_a or not date_b or date_a == date_b:
        raise ValueError("يجب اختيار تاريخين مختلفين للتبديل.")

    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = _ensure_wednesday_schedule_tab(target_db)
    values = safe_execute(lambda: ws.get_all_values())
    if not values or len(values) < 2:
        raise ValueError("تبويب Schedule في شيت الأربعاء فارغ.")

    headers = [str(h).strip() for h in values[0]]
    swap_cols = ["Session_Type", "Display_Title", "Reading_Details", "Duration"]
    for col in ["Date"] + swap_cols:
        if col not in headers:
            raise ValueError(f"العمود الأساسي '{col}' غير موجود في تبويب Schedule للأربعاء.")

    d_idx = headers.index("Date")
    found = {}
    for r_num, row_vals in enumerate(values[1:], start=2):
        row_date = normalize_iso_date(row_vals[d_idx] if d_idx < len(row_vals) else "")
        if row_date in (date_a, date_b):
            found[row_date] = {
                "row_num": r_num,
                **{
                    col: (row_vals[headers.index(col)].strip() if headers.index(col) < len(row_vals) else "")
                    for col in swap_cols
                },
            }

    if date_a not in found or date_b not in found:
        raise ValueError("تعذر العثور على أحد التاريخين في تبويب Schedule للأربعاء.")

    row_a = found[date_a]
    row_b = found[date_b]

    cells = []
    for col in swap_cols:
        c_idx = headers.index(col) + 1
        cells.append(gspread.Cell(row=row_a["row_num"], col=c_idx, value=row_b[col]))
        cells.append(gspread.Cell(row=row_b["row_num"], col=c_idx, value=row_a[col]))

    safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
    get_wednesday_schedule_records.clear()


def _normalize_reading_key(text):
    """Normalize whitespace and quotes when matching a chapter title against canonical book loops."""
    cleaned = str(text or "").strip().replace('"', "").replace("“", "").replace("”", "")
    return re.sub(r"\s+", " ", cleaned)


def infer_wednesday_continuation_state(existing_records):
    """
    Inspect existing Wednesday Schedule rows to determine seamless continuation cursors:
      - last_counter: Reading_Counter of the latest row (so odd/even book alternation continues)
      - next_wb_idx: next index in WEDNESDAY_WHITE_BOOK_CYCLE (0..12)
      - next_bb_idx: next index in WEDNESDAY_BIG_BOOK_CYCLE (0..13)
      - next_wednesday_date: datetime.date for the next Wednesday after the last row
    """
    wb_cycle = portal_config.WEDNESDAY_WHITE_BOOK_CYCLE
    bb_cycle = portal_config.WEDNESDAY_BIG_BOOK_CYCLE
    wb_lookup = {_normalize_reading_key(item): idx for idx, item in enumerate(wb_cycle)}
    bb_lookup = {_normalize_reading_key(item): idx for idx, item in enumerate(bb_cycle)}

    if not existing_records:
        return {
            "last_date": "",
            "next_wednesday_date": date(2027, 1, 6),
            "last_counter": 0,
            "next_wb_idx": 0,
            "next_bb_idx": 0,
        }

    ordered = sorted(existing_records, key=lambda x: x["Date"])
    latest = ordered[-1]
    latest_d = datetime.strptime(latest["Date"], "%Y-%m-%d").date()
    next_wed = latest_d + timedelta(days=7)
    if next_wed.weekday() != 2:
        next_wed = next_wed + timedelta(days=(2 - next_wed.weekday()) % 7)

    last_counter = _parse_int(latest.get("Reading_Counter", 0), 0)
    if last_counter <= 0:
        last_counter = sum(
            1 for r in ordered
            if r.get("Session_Type") in (
                portal_config.WEDNESDAY_TYPE_WHITE_BOOK,
                portal_config.WEDNESDAY_TYPE_BIG_BOOK,
            )
        )

    next_wb_idx = 0
    for r in reversed(ordered):
        if r.get("Session_Type") == portal_config.WEDNESDAY_TYPE_WHITE_BOOK:
            key = _normalize_reading_key(r.get("Reading_Details", ""))
            if key in wb_lookup:
                next_wb_idx = (wb_lookup[key] + 1) % len(wb_cycle)
                break

    next_bb_idx = 0
    for r in reversed(ordered):
        if r.get("Session_Type") == portal_config.WEDNESDAY_TYPE_BIG_BOOK:
            key = _normalize_reading_key(r.get("Reading_Details", ""))
            if key in bb_lookup:
                next_bb_idx = (bb_lookup[key] + 1) % len(bb_cycle)
                break

    return {
        "last_date": latest["Date"],
        "next_wednesday_date": next_wed,
        "last_counter": last_counter,
        "next_wb_idx": next_wb_idx,
        "next_bb_idx": next_bb_idx,
    }


def build_wednesday_schedule_rows(
    start_wednesday,
    weeks_count=52,
    start_counter=0,
    start_wb_idx=0,
    start_bb_idx=0,
):
    """
    Build pure list-of-lists Wednesday Schedule rows starting on start_wednesday:
      - 1st Wednesday of each Gregorian month (day <= 7): Step Workshop (counter pauses)
      - All other Wednesdays: Reading_Counter += 1; odd -> White Book (13-unit loop),
        even -> Big Book (14-unit loop), with Umm al-Qura Hijri dates & holiday notes.
    """
    if start_wednesday.weekday() != 2:
        raise ValueError("تاريخ البداية يجب أن يكون يوم أربعاء.")

    wb_cycle = portal_config.WEDNESDAY_WHITE_BOOK_CYCLE
    bb_cycle = portal_config.WEDNESDAY_BIG_BOOK_CYCLE
    counter = int(start_counter)
    wb_idx = int(start_wb_idx)
    bb_idx = int(start_bb_idx)
    rows = []

    for i in range(int(weeks_count)):
        d_obj = start_wednesday + timedelta(days=7 * i)
        hy, hm, hd, hname = greg_to_hijri_makkah(d_obj)
        hijri_str = f"{hd} {hname} {hy} هـ"
        holiday_note = get_hijri_holiday_note(hm, hd)

        if d_obj.day <= 7:
            stype = portal_config.WEDNESDAY_TYPE_WORKSHOP
            title = portal_config.WEDNESDAY_DEFAULT_TITLES[stype]
            reading = portal_config.WEDNESDAY_WORKSHOP_DETAILS
            duration = portal_config.WEDNESDAY_WORKSHOP_DURATION
        else:
            counter += 1
            if counter % 2 == 1:
                stype = portal_config.WEDNESDAY_TYPE_WHITE_BOOK
                title = portal_config.WEDNESDAY_DEFAULT_TITLES[stype]
                reading = wb_cycle[wb_idx % len(wb_cycle)]
                wb_idx += 1
            else:
                stype = portal_config.WEDNESDAY_TYPE_BIG_BOOK
                title = portal_config.WEDNESDAY_DEFAULT_TITLES[stype]
                reading = bb_cycle[bb_idx % len(bb_cycle)]
                bb_idx += 1
            duration = portal_config.WEDNESDAY_REGULAR_DURATION

        rows.append([
            d_obj.strftime("%Y-%m-%d"),
            hijri_str,
            holiday_note,
            stype,
            title,
            reading,
            duration,
            counter,
        ])
    return rows


def generate_next_wednesday_year_schedule(
    target_sheet_id,
    start_wednesday_date=None,
    weeks_count=52,
    reset_cycles=False,
):
    """
    Append the next 52 Wednesdays to Wednesday's Schedule tab without touching past archives.
    Continues Reading_Counter, White Book (13-unit) cursor, and Big Book (14-unit) cursor
    seamlessly unless reset_cycles=True. Performs a live read first to prevent duplicate dates.
    Returns (rows_added: int, start_iso: str, end_iso: str).
    """
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = _ensure_wednesday_schedule_tab(target_db)
    existing = _parse_wednesday_schedule_values(safe_execute(lambda: ws.get_all_values()))
    existing_dates = {r["Date"] for r in existing}

    cont = infer_wednesday_continuation_state(existing)
    if start_wednesday_date is None:
        start_wednesday_date = cont["next_wednesday_date"]

    if start_wednesday_date.weekday() != 2:
        days_to_wed = (2 - start_wednesday_date.weekday()) % 7
        start_wednesday_date = start_wednesday_date + timedelta(days=days_to_wed)

    start_counter = cont["last_counter"]
    start_wb_idx = 0 if reset_cycles else cont["next_wb_idx"]
    start_bb_idx = 0 if reset_cycles else cont["next_bb_idx"]

    new_rows = [
        r for r in build_wednesday_schedule_rows(
            start_wednesday_date,
            weeks_count=weeks_count,
            start_counter=start_counter,
            start_wb_idx=start_wb_idx,
            start_bb_idx=start_bb_idx,
        )
        if r[0] not in existing_dates
    ]
    if not new_rows:
        return 0, "", ""

    safe_execute(lambda: ws.append_rows(new_rows, value_input_option="RAW"))
    get_wednesday_schedule_records.clear()
    return len(new_rows), new_rows[0][0], new_rows[-1][0]


def update_crucible_config_values(target_sheet_id, updates_dict):
    """Update key-value settings inside Crucible_Config (appending missing keys) and clear cache."""
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    try:
        ws = safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_CONFIG_TAB_NAME))
    except gspread.exceptions.WorksheetNotFound:
        ws = safe_execute(
            lambda: target_db.add_worksheet(title=portal_config.CRUCIBLE_CONFIG_TAB_NAME, rows=100, cols=3)
        )
        _update_range_compat(ws, "A1:C1", [["Key", "Value", "Description"]], value_input_option="RAW")

    values = safe_execute(lambda: ws.get_all_values())
    key_to_row = {}
    for r_num, row_vals in enumerate(values[1:], start=2):
        k = str(row_vals[0]).strip() if row_vals else ""
        if k:
            key_to_row[k] = r_num

    cells = []
    rows_to_append = []
    for k, v in updates_dict.items():
        val_str = "TRUE" if v is True else ("FALSE" if v is False else str(v).strip())
        if k in key_to_row:
            cells.append(gspread.Cell(row=key_to_row[k], col=2, value=val_str))
        else:
            rows_to_append.append([k, val_str, ""])

    if cells:
        safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
    if rows_to_append:
        safe_execute(lambda: ws.append_rows(rows_to_append, value_input_option="RAW"))
    load_crucible_config.clear()


def admin_update_booking_row(target_sheet_id, row_num, new_priority, new_status, new_notes=None):
    """Admin override for a specific row's Priority, Status, and optional Notes in Crucible_Bookings."""
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    ws = safe_execute(lambda: target_db.worksheet(portal_config.CRUCIBLE_BOOKINGS_TAB_NAME))
    headers = [str(h).strip() for h in safe_execute(lambda: ws.row_values(1))]

    cells = []
    if "Priority" in headers:
        cells.append(gspread.Cell(row=row_num, col=headers.index("Priority") + 1, value=str(new_priority).upper()))
    if "Status" in headers:
        cells.append(gspread.Cell(row=row_num, col=headers.index("Status") + 1, value=str(new_status).upper()))
    if new_notes is not None and "Notes" in headers:
        cells.append(gspread.Cell(row=row_num, col=headers.index("Notes") + 1, value=str(new_notes).strip()[:250]))

    if cells:
        safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
        get_crucible_bookings_records.clear()


def clear_all_portal_caches():
    """Clear all Streamlit data caches and in-process check-in memory."""
    get_meetings_data.clear()
    get_cached_registered_emails.clear()
    _fetch_todays_attendees_from_sheet.clear()
    get_sunday_schedule_records.clear()
    get_wednesday_schedule_records.clear()
    load_crucible_config.clear()
    get_crucible_bookings_records.clear()
    with _WRITE_LOCK:
        _RECORDED_CHECKINS.clear()


# ==========================================
# 🗑️ SUNDAY REMOVAL LOG & ACCOUNT SELF-DELETION
# ==========================================
def get_latest_sunday_removal(sun_db, email_to_check):
    """Return the most recent removal datetime (naive Baghdad time) from Removal Log, or None (canonical-aware)."""
    target_canon = canonicalize_email(email_to_check)
    try:
        log_tab = safe_execute(lambda: sun_db.worksheet(portal_config.REMOVAL_LOG_TAB_NAME))
        rows = safe_execute(lambda: log_tab.get_all_values())
        if not rows or len(rows) < 2:
            return None

        header_row = rows[0]
        ts_idx = resolve_column_index_0based(header_row, "timestamp", fallback_idx=0)
        email_idx = resolve_column_index_0based(header_row, "email", fallback_idx=1)

        latest_dt = None
        for row in rows[1:]:
            if len(row) > max(ts_idx, email_idx) and canonicalize_email(row[email_idx]) == target_canon:
                ts = pd.to_datetime(str(row[ts_idx]).strip(), errors="coerce")
                if pd.notna(ts):
                    ts_naive = ts.to_pydatetime().replace(tzinfo=None)
                    if latest_dt is None or ts_naive > latest_dt:
                        latest_dt = ts_naive
        return latest_dt
    except gspread.exceptions.WorksheetNotFound:
        return None
    except Exception:
        return None


def log_sunday_self_removal(sun_db, deleted_email, baghdad_tz):
    """
    Record a Sunday self-deletion immediately in 'Removal Log' to prevent bypass.
    Returns (success: bool, error_msg: str|None).
    """
    try:
        try:
            log_tab = safe_execute(lambda: sun_db.worksheet(portal_config.REMOVAL_LOG_TAB_NAME))
        except gspread.exceptions.WorksheetNotFound:
            log_tab = safe_execute(
                lambda: sun_db.add_worksheet(
                    title=portal_config.REMOVAL_LOG_TAB_NAME,
                    rows=1000,
                    cols=len(portal_config.REMOVAL_LOG_HEADERS),
                )
            )
            _update_range_compat(log_tab, "A1:C1", [portal_config.REMOVAL_LOG_HEADERS], value_input_option="RAW")

        baghdad_ts = datetime.now(baghdad_tz).strftime("%Y-%m-%d %H:%M:%S")
        safe_execute(
            lambda: log_tab.insert_row(
                [baghdad_ts, deleted_email, "Streamlit Self-Delete"],
                index=2,
                value_input_option="RAW",
            )
        )
        return True, None
    except Exception as exc:
        return False, str(exc)


def _cancel_upcoming_crucible_for_deleted_member(sun_db, deleted_email, today_iso):
    """Silently cancel upcoming Crucible bookings when a Sunday member deletes their account."""
    target_canon = canonicalize_email(deleted_email)
    try:
        ws = safe_execute(lambda: sun_db.worksheet(portal_config.CRUCIBLE_BOOKINGS_TAB_NAME))
        values = safe_execute(lambda: ws.get_all_values())
        if not values or len(values) < 2:
            return
        headers = [str(h).strip() for h in values[0]]
        if "Crucible_Date" not in headers or "Email" not in headers or "Status" not in headers:
            return
        d_idx = headers.index("Crucible_Date")
        e_idx = headers.index("Email")
        s_idx = headers.index("Status")
        cells = []
        for row_num, row_vals in enumerate(values[1:], start=2):
            b_date = normalize_iso_date(row_vals[d_idx] if d_idx < len(row_vals) else "")
            b_email = (row_vals[e_idx] if e_idx < len(row_vals) else "").strip().lower()
            b_status = (row_vals[s_idx] if s_idx < len(row_vals) else "").strip().upper()
            if canonicalize_email(b_email) == target_canon and b_date >= today_iso and b_status != "CANCELLED":
                cells.append(gspread.Cell(row=row_num, col=s_idx + 1, value="CANCELLED"))
        if cells:
            safe_execute(lambda: ws.update_cells(cells, value_input_option="RAW"))
            get_crucible_bookings_records.clear()
    except Exception:
        pass


def delete_email_from_all_meetings(delete_email, baghdad_tz):
    """
    Delete delete_email (and any canonical Gmail alias) from Registration across all configured
    meetings, log Sunday removals, and cancel any upcoming Crucible bookings.
    Returns dict: {"deleted_from_any": bool, "warnings": list[str]}.
    """
    clean_delete = str(delete_email or "").strip().lower()
    target_canon = canonicalize_email(clean_delete)

    with _WRITE_LOCK:
        client = get_google_client()
        meetings_data_del = get_meetings_data()
        deleted_from_any = False
        warnings = []
        seen_targets = set()
        today_iso = datetime.now(baghdad_tz).strftime("%Y-%m-%d")

        if meetings_data_del.empty or "Meeting Day" not in meetings_data_del.columns:
            return {"deleted_from_any": False, "warnings": []}

        for _, row_info in meetings_data_del.iterrows():
            meeting_day = str(row_info.get("Meeting Day", "")).strip()
            target_id_del = str(row_info.get("Target Sheet ID", "")).strip()
            if not target_id_del or target_id_del in seen_targets:
                continue
            seen_targets.add(target_id_del)

            try:
                target_db_del = safe_execute(lambda tid=target_id_del: client.open_by_key(tid))
                reg_tab_del = safe_execute(
                    lambda d=target_db_del: d.worksheet(portal_config.REGISTRATION_TAB_NAME)
                )

                header_row = safe_execute(lambda t=reg_tab_del: t.row_values(1))
                email_col_1based = resolve_column_index_0based(header_row, "email", fallback_idx=1) + 1
                emails_col = safe_execute(lambda t=reg_tab_del, c=email_col_1based: t.col_values(c))

                rows_to_delete = [
                    idx
                    for idx, val in enumerate(emails_col[1:], start=2)
                    if canonicalize_email(val) == target_canon
                ]

                for row_num in reversed(rows_to_delete):
                    safe_execute(lambda t=reg_tab_del, r=row_num: t.delete_rows(r))
                    deleted_from_any = True

                if rows_to_delete and meeting_day == "الأحد":
                    logged_ok, log_err = log_sunday_self_removal(target_db_del, clean_delete, baghdad_tz)
                    if not logged_ok:
                        warnings.append(f"تم الحذف بنجاح، لكن تعذر توثيق سجل الإزالة تلقائياً: {log_err}")
                    _cancel_upcoming_crucible_for_deleted_member(target_db_del, clean_delete, today_iso)
            except Exception:
                continue

        if deleted_from_any:
            get_cached_registered_emails.clear()

        return {"deleted_from_any": deleted_from_any, "warnings": warnings}


# ==========================================
# 🔒 SUNDAY ELIGIBILITY EVALUATION
# ==========================================
def evaluate_sunday_eligibility(email_to_check, baghdad_tz):
    """
    Check whether email_to_check is already registered in Sunday, registered in Wednesday,
    and has attended >= 4 unique Wednesday sessions in the last 90 days (or post-removal).
    Uses canonical Gmail matching to prevent duplicate registrations or Removal Log bypass.
    """
    target_canon = canonicalize_email(email_to_check)
    client = get_google_client()
    meetings_data_all = get_meetings_data()

    sun_info = get_meeting_info(meetings_data_all, "الأحد")
    wed_info = get_meeting_info(meetings_data_all, "الأربعاء")
    if sun_info is None or wed_info is None:
        return {"status": "error", "message": "تعذر العثور على إعدادات اجتماع الأحد أو الأربعاء في الملف الرئيسي."}

    sun_sheet_id = str(sun_info["Target Sheet ID"]).strip()
    sun_db = safe_execute(lambda: client.open_by_key(sun_sheet_id))
    sun_reg_tab = safe_execute(lambda: sun_db.worksheet(portal_config.REGISTRATION_TAB_NAME))
    sun_emails_clean = _extract_registered_emails_from_tab(sun_reg_tab)

    if is_email_in_list(email_to_check, sun_emails_clean):
        return {"status": "already_registered"}

    latest_removal_dt = get_latest_sunday_removal(sun_db, email_to_check)

    wed_sheet_id = str(wed_info["Target Sheet ID"]).strip()
    wed_db = safe_execute(lambda: client.open_by_key(wed_sheet_id))
    wed_reg_tab = safe_execute(lambda: wed_db.worksheet(portal_config.REGISTRATION_TAB_NAME))
    wed_reg_clean = _extract_registered_emails_from_tab(wed_reg_tab)

    if not is_email_in_list(email_to_check, wed_reg_clean):
        return {
            "status": "not_in_wednesday",
            "latest_removal_dt": latest_removal_dt,
        }

    wed_att_tab = _get_attendance_tab(wed_db)
    wed_values = safe_execute(lambda: wed_att_tab.get_all_values())
    if not wed_values or len(wed_values) < 2:
        return {"status": "no_attendance_records"}

    header_row = wed_values[0]
    ts_idx = resolve_column_index_0based(header_row, "timestamp", fallback_idx=None)
    email_idx = resolve_column_index_0based(header_row, "email", fallback_idx=None)
    if ts_idx is None:
        return {"status": "no_attendance_records"}
    if email_idx is None:
        return {"status": "missing_email_column"}

    matched_timestamps = []
    for row in wed_values[1:]:
        if len(row) > max(ts_idx, email_idx):
            if canonicalize_email(row[email_idx]) == target_canon:
                matched_timestamps.append(str(row[ts_idx]).strip())

    if not matched_timestamps:
        unique_days_count = 0
        counted_from_removal = latest_removal_dt is not None
    else:
        parsed_ts = pd.to_datetime(pd.Series(matched_timestamps), errors="coerce")
        if getattr(parsed_ts.dt, "tz", None) is not None:
            parsed_ts = parsed_ts.dt.tz_convert(portal_config.BAGHDAD_TZ_NAME).dt.tz_localize(None)

        cutoff_90 = datetime.now(baghdad_tz).replace(tzinfo=None) - timedelta(
            days=portal_config.SUNDAY_ELIGIBILITY_LOOKBACK_DAYS
        )

        if latest_removal_dt is not None and latest_removal_dt > cutoff_90:
            recent_ts = parsed_ts[parsed_ts > latest_removal_dt]
            counted_from_removal = True
        else:
            recent_ts = parsed_ts[parsed_ts >= cutoff_90]
            counted_from_removal = False

        unique_days_count = int(recent_ts.dt.date.nunique())

    required = portal_config.SUNDAY_REQUIRED_WED_MEETINGS

    if unique_days_count >= required:
        return {"status": "eligible", "count": unique_days_count}

    return {
        "status": "insufficient_attendance",
        "count": unique_days_count,
        "meetings_left": required - unique_days_count,
        "counted_from_removal": counted_from_removal,
        "latest_removal_dt": latest_removal_dt,
    }


# ==========================================
# 🔌 SPECIAL SESSION / PARALLEL ROOM / CANCELLATION NOTICE
# ==========================================
def resolve_crucible_parallel_link(crucible_cfg, sun_info, target_date_str):
    """
    Resolve today's dedicated parallel room URL for a Sunday CRUCIBLE night:
      1) Per-date PARALLEL_LINK_OVERRIDE from Crucible_Config (if valid URL and
         OVERRIDE_FOR_DATE is empty or matches target_date_str).
      2) Master Sheet's Parallel Meeting Link fallback.
    Returns (url: str, source_label: str).
    """
    norm_target = normalize_iso_date(target_date_str)
    override_date = normalize_iso_date((crucible_cfg or {}).get("OVERRIDE_FOR_DATE", ""))
    override_url = str((crucible_cfg or {}).get("PARALLEL_LINK_OVERRIDE", "")).strip()

    if _is_valid_http_url(override_url) and (not override_date or override_date == norm_target):
        return override_url, "Crucible_Config Override"

    links = resolve_meeting_links(sun_info)
    master_parallel = str(links.get("parallel_link", "")).strip()
    if _is_valid_http_url(master_parallel):
        return master_parallel, "Master Sheet"

    return "", "MISSING"


def get_active_room_notice(meetings_data, selected_meeting, today_date_str):
    """
    Return a structured notice dict when:
      - Sunday is CANCELLED or CRUCIBLE in Schedule.
      - Wednesday is CANCELLED ('اجتماع ملغى' / 'CANCELLED') in Schedule.
    Returns None for all regular open meetings.
    """
    day_clean = str(selected_meeting).strip()
    if day_clean not in ("الأحد", "الأربعاء"):
        return None

    if day_clean == "الأربعاء":
        wed_info = get_meeting_info(meetings_data, "الأربعاء")
        if wed_info is None:
            return None

        wed_sheet_id = str(wed_info.get("Target Sheet ID", "")).strip()
        if not wed_sheet_id:
            return None

        entry = get_wednesday_schedule_entry(wed_sheet_id, today_date_str)
        if not entry:
            return None

        if _is_cancelled_session(entry.get("Session_Type", "")):
            title = entry.get("Display_Title") or "اجتماع الأربعاء ملغى لهذا الأسبوع"
            details = str(entry.get("Reading_Details", "")).strip()
            holiday = str(entry.get("Holiday_Note", "")).strip()
            extra_lines = []
            if holiday:
                extra_lines.append(f"🌙 **المناسبة:** {holiday}")
            if details and details != title:
                extra_lines.append(f"📝 **التفاصيل:** {details}")
            extra_block = ("\n\n" + "\n\n".join(extra_lines)) if extra_lines else ""
            return {
                "session_type": "CANCELLED",
                "display_title": title,
                "allow_parallel": False,
                "parallel_link": "",
                "message": (
                    f"⏸️ **{title}.**{extra_block}\n\n"
                    "✅ **إعفاء تام من الغياب:** جميع أعضاء اجتماع الأربعاء معفيّون تلقائياً من احتساب الغياب لهذا الأسبوع."
                ),
            }
        return None

    # Sunday ('الأحد')
    sun_info = get_meeting_info(meetings_data, "الأحد")
    if sun_info is None:
        return None

    sun_sheet_id = str(sun_info.get("Target Sheet ID", "")).strip()
    if not sun_sheet_id:
        return None

    entry = get_schedule_entry(sun_sheet_id, today_date_str)
    if not entry:
        return None

    session_type = entry.get("Session_Type", "REGULAR")
    if _is_cancelled_session(session_type):
        title = entry.get("Display_Title") or "اجتماع الأحد ملغى لهذا الأسبوع"
        details = str(entry.get("Reading_Details", "")).strip()
        holiday = str(entry.get("Holiday_Note", "")).strip()
        extra_lines = []
        if holiday:
            extra_lines.append(f"🌙 **المناسبة:** {holiday}")
        if details and details != title:
            extra_lines.append(f"📝 **التفاصيل:** {details}")
        extra_block = ("\n\n" + "\n\n".join(extra_lines)) if extra_lines else ""
        return {
            "session_type": "CANCELLED",
            "display_title": title,
            "allow_parallel": False,
            "parallel_link": "",
            "message": (
                f"⏸️ **{title}.**{extra_block}\n\n"
                "✅ **إعفاء تام من الغياب:** جميع أعضاء اجتماع الأحد معفيّون تلقائياً من احتساب الغياب لهذا الأسبوع."
            ),
        }

    if session_type == "CRUCIBLE":
        crucible_cfg = load_crucible_config(sun_sheet_id)
        parallel_enabled = bool(crucible_cfg.get("PARALLEL_ZOOM_ENABLED", True))
        resolved_parallel, link_source = resolve_crucible_parallel_link(
            crucible_cfg, sun_info, today_date_str
        )
        if parallel_enabled:
            crucible_msg = (
                "🔥 **اجتماع الأحد الاعتيادي ملغى الليلة** نظراً لانعقاد الجلسة الشهرية المغلقة لـ **«بوتقة التعافي»** "
                "(للمسجّلين مسبقاً عبر روابط Google Meet المرسلة بالبريد الإلكتروني).\n\n"
                "🤝 **البوابة مفتوحة لبقية الأعضاء:** يمكنكم الدخول أدناه إلى **قاعة Zoom المخصّصة لهذا اليوم (الاجتماع الموازي)**.\n\n"
                "✅ **إعفاء تام من الغياب:** جميع أعضاء اجتماع الأحد معفيّون تلقائياً من احتساب الغياب لهذه الليلة (سواء حضروا القاعة الموازية أم لا)."
            )
        else:
            crucible_msg = (
                "🔥 **اجتماع الأحد الاعتيادي ملغى الليلة** نظراً لانعقاد الجلسة الشهرية المغلقة لـ **«بوتقة التعافي»** "
                "(للمسجّلين مسبقاً عبر روابط Google Meet المرسلة بالبريد الإلكتروني).\n\n"
                "🔒 **قاعة البوابة مغلقة الليلة** (لا تتوفر قاعة موازية هذا الشهر).\n\n"
                "✅ **إعفاء تام من الغياب:** جميع أعضاء اجتماع الأحد معفيّون تلقائياً من احتساب الغياب لهذه الليلة."
            )
        return {
            "session_type": "CRUCIBLE",
            "display_title": entry.get("Display_Title") or "اجتماع بوتقة التعافي",
            "allow_parallel": parallel_enabled,
            "parallel_link": resolved_parallel if parallel_enabled else "",
            "link_source": link_source,
            "message": crucible_msg,
        }

    return None
