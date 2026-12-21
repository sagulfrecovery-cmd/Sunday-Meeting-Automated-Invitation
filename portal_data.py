from datetime import datetime, timedelta
import time

import gspread
import pandas as pd
import streamlit as st
from google.oauth2.service_account import Credentials

import portal_config


# ==========================================
# 🛡️ RETRY & HEADER RESOLUTION HELPERS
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


def _extract_registered_emails_from_tab(reg_tab):
    """Extract normalized lowercase emails from a Registration tab using header resolution."""
    records = safe_execute(lambda: reg_tab.get_all_records())
    reg_df = pd.DataFrame(records)
    if reg_df.empty:
        return []

    email_col = resolve_column_name(reg_df.columns, "email")
    if email_col is not None:
        series = reg_df[email_col]
    elif reg_df.shape[1] >= 2:
        series = reg_df.iloc[:, 1]
    else:
        return []

    return [
        str(val).strip().lower()
        for val in series.tolist()
        if str(val).strip() and str(val).strip().lower() != "nan"
    ]


def _get_attendance_tab(target_db):
    """Return the Attendance worksheet, falling back to sheet1 to match live behavior."""
    try:
        return safe_execute(lambda: target_db.worksheet(portal_config.ATTENDANCE_TAB_NAME))
    except Exception:
        return safe_execute(lambda: target_db.sheet1)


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


# ==========================================
# 📥 ATTENDANCE & REGISTRATION READS
# ==========================================
@st.cache_data(ttl=portal_config.TTL_TODAYS_ATTENDEES)
def get_todays_attendees(target_sheet_id, today_date_str):
    """Return a cached set of lowercase emails who checked in on today_date_str."""
    try:
        client = get_google_client()
        target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
        attendance_tab = _get_attendance_tab(target_db)
        records = safe_execute(lambda: attendance_tab.get_all_values())

        attended_emails = set()
        if records and len(records) > 1:
            header_row = records[0]
            ts_idx = resolve_column_index_0based(header_row, "timestamp", fallback_idx=0)
            email_idx = resolve_column_index_0based(header_row, "email", fallback_idx=1)

            for row in records[1:]:
                if len(row) > max(ts_idx, email_idx):
                    row_time = str(row[ts_idx]).strip()
                    row_email = str(row[email_idx]).strip().lower()
                    if not row_email or row_email == "nan":
                        continue
                    if row_time.startswith(today_date_str):
                        attended_emails.add(row_email)
                    else:
                        parsed_ts = pd.to_datetime(row_time, errors="coerce")
                        if pd.notna(parsed_ts) and parsed_ts.strftime("%Y-%m-%d") == today_date_str:
                            attended_emails.add(row_email)
        return attended_emails
    except Exception:
        return set()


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


# ==========================================
# ✍️ CHECK-IN & REGISTRATION WRITES
# ==========================================
def record_attendance_checkin(target_sheet_id, user_email, baghdad_tz):
    """Record a member's check-in timestamp in Baghdad time and invalidate today's attendance cache."""
    baghdad_time = datetime.now(baghdad_tz).strftime("%Y-%m-%d %H:%M:%S")
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    attendance_tab = _get_attendance_tab(target_db)
    safe_execute(lambda: attendance_tab.insert_row([baghdad_time, user_email], index=2))
    get_todays_attendees.clear()


def register_member_email(target_sheet_id, user_email, baghdad_tz):
    """Insert a new member registration row into Registration and invalidate the email cache."""
    client = get_google_client()
    target_db = safe_execute(lambda: client.open_by_key(str(target_sheet_id).strip()))
    reg_tab = safe_execute(lambda: target_db.worksheet(portal_config.REGISTRATION_TAB_NAME))

    now_bg = datetime.now(baghdad_tz)
    baghdad_time = (
        f"{now_bg.month}/{now_bg.day}/{now_bg.year} "
        f"{now_bg.hour}:{now_bg.minute:02d}:{now_bg.second:02d}"
    )

    safe_execute(
        lambda: reg_tab.insert_row(
            [baghdad_time, user_email, portal_config.LEGAL_ADULT_PLEDGE_RECORD, 0],
            index=2,
            value_input_option="USER_ENTERED",
        )
    )
    get_cached_registered_emails.clear()


# ==========================================
# 🗑️ SUNDAY REMOVAL LOG & ACCOUNT SELF-DELETION
# ==========================================
def get_latest_sunday_removal(sun_db, email_to_check):
    """Return the most recent removal datetime (naive Baghdad time) from Removal Log, or None."""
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
            if len(row) > max(ts_idx, email_idx) and str(row[email_idx]).strip().lower() == email_to_check:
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
            safe_execute(lambda: log_tab.update("A1:C1", [portal_config.REMOVAL_LOG_HEADERS]))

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


def delete_email_from_all_meetings(delete_email, baghdad_tz):
    """
    Delete delete_email from Registration across all configured meetings and log Sunday removals.
    Returns dict: {"deleted_from_any": bool, "warnings": list[str]}.
    """
    client = get_google_client()
    meetings_data_del = get_meetings_data()
    deleted_from_any = False
    warnings = []
    seen_targets = set()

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
                if str(val).strip().lower() == delete_email
            ]

            for row_num in reversed(rows_to_delete):
                safe_execute(lambda t=reg_tab_del, r=row_num: t.delete_rows(r))
                deleted_from_any = True

            if rows_to_delete and meeting_day == "الأحد":
                logged_ok, log_err = log_sunday_self_removal(target_db_del, delete_email, baghdad_tz)
                if not logged_ok:
                    warnings.append(f"تم الحذف بنجاح، لكن تعذر توثيق سجل الإزالة تلقائياً: {log_err}")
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
    Returns a structured status dictionary for tab_sunday.py.
    """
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

    if email_to_check in sun_emails_clean:
        return {"status": "already_registered"}

    latest_removal_dt = get_latest_sunday_removal(sun_db, email_to_check)

    wed_sheet_id = str(wed_info["Target Sheet ID"]).strip()
    wed_db = safe_execute(lambda: client.open_by_key(wed_sheet_id))
    wed_reg_tab = safe_execute(lambda: wed_db.worksheet(portal_config.REGISTRATION_TAB_NAME))
    wed_reg_clean = _extract_registered_emails_from_tab(wed_reg_tab)

    if email_to_check not in wed_reg_clean:
        return {
            "status": "not_in_wednesday",
            "latest_removal_dt": latest_removal_dt,
        }

    wed_att_tab = _get_attendance_tab(wed_db)
    wed_records = safe_execute(lambda: wed_att_tab.get_all_records())
    wed_df = pd.DataFrame(wed_records)

    ts_col = resolve_column_name(wed_df.columns, "timestamp") if not wed_df.empty else None
    if wed_df.empty or not ts_col:
        return {"status": "no_attendance_records"}

    email_col = resolve_column_name(wed_df.columns, "email")
    if not email_col:
        return {"status": "missing_email_column"}

    user_att = wed_df[wed_df[email_col].astype(str).str.lower().str.strip() == email_to_check].copy()
    parsed_ts = pd.to_datetime(user_att[ts_col], errors="coerce")
    if getattr(parsed_ts.dt, "tz", None) is not None:
        parsed_ts = parsed_ts.dt.tz_convert(portal_config.BAGHDAD_TZ_NAME).dt.tz_localize(None)
    user_att["__parsed_ts"] = parsed_ts

    cutoff_90 = datetime.now(baghdad_tz).replace(tzinfo=None) - timedelta(
        days=portal_config.SUNDAY_ELIGIBILITY_LOOKBACK_DAYS
    )

    if latest_removal_dt is not None and latest_removal_dt > cutoff_90:
        recent_att = user_att[user_att["__parsed_ts"] > latest_removal_dt]
        counted_from_removal = True
    else:
        recent_att = user_att[user_att["__parsed_ts"] >= cutoff_90]
        counted_from_removal = False

    unique_days_count = int(recent_att["__parsed_ts"].dt.date.nunique())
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
# 🔌 PHASE 3 EXTENSION HOOK (CLOSED-ROOM NOTICE)
# ==========================================
def get_active_room_notice(meetings_data, selected_meeting, today_date_str):
    """
    Phase 3 extension hook: return a custom closed-room notice dict when a special session
    (such as 'بوتقة التعافي') closes the regular Zoom room. Returns None in Phase 1.
    """
    return None